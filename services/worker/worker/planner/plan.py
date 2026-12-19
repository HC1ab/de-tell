"""LLM 토큰 계획 (PRD 8절 1단계, 9절). 담당: #26

LLM은 TokenPlan JSON만 낸다. 스키마·잠금·프리셋 범위를 벗어난 값은 버리고, 실패하면 최대 2회 재요청 후 그 안을 버린다.
프롬프트는 prompts/에 버전을 붙여 두고 TokenPlan.prompt_version에 기록한다.

흐름
    입력 정리(_context) ─ LLM 1회(3안 + 확률을 한 번에, Verbalized Sampling) ─ 안마다 검사(_check)
    ─ 통과 못 한 안만 오류를 붙여 다시 요청 (최대 config planner.max_retries회) ─ 끝까지 못 넘으면 그 안을 버림

검사 두 단계 (9절 '벗어난 값은 버린다', 14.9절)
- 값 하나만 버림: 모르는 역할, 잠근·고정 토큰, 형식이 틀린 값, 글꼴 풀 밖의 글꼴, 원인이 없거나 모르는 원인
- 안 전체를 다시 요청: JSON·스키마 오류, 바뀐 토큰 없음, 본문 대비 미달, 프리셋 범위 밖

'누구에게나 나올 기본값'과 비교해 고치는 단계(8절 1단계)는 출력 형식 안의 generic → revision → tokens 순서로 한 번에 받는다
(호출 한 번으로 시간 예산 estimate_s.plan 안에 둔다). 효과는 튜닝(#40)에서 별도 호출 방식과 비교한다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from common.settings import get_settings
from worker.contracts.diagnosis import Diagnosis
from worker.contracts.dna import StyleDna
from worker.contracts.selection import RefAttr, Selection
from worker.contracts.style import StyleVector
from worker.contracts.tokens import Cause, CauseType, Token, TokenPlan, TokenRole, TokenSet, Variant
from worker.guards.cliche import user_axes
from worker.guards.diversity import style_vector
from worker.llm import LlmClient, LlmError, get_client
from worker.presets import PresetRange, load_presets, recommend
from worker.tokens.palette import variant_palettes
from worker.utils.color import contrast, to_hex
from worker.utils.config import load_yaml
from worker.utils.style_axes import font_families

R = TokenRole
LABELS = ("conservative", "balanced", "bold")
PROMPT_MARK = "<!-- prompt -->"
_TYPES = {"color": "color", "font": "fontFamily", "radius": "dimension", "shadow": "shadow"}
_GENERIC = {"serif": "serif", "sans": "sans-serif", "display": "sans-serif", "handwriting": "cursive"}
_RADIUS = re.compile(r"^\d+(\.\d+)?px$")
_SHADOW_BAD = re.compile(r"[;{}<>\\]|url\(|expression", re.I)
_SIGNAL_ID = re.compile(r"^[SC]\d{2}$")


class PlannerUnavailable(NotImplementedError):
    """LLM 설정(LLM_PROVIDER·LLM_MODEL·LLM_API_KEY)이 없다. tasks가 NOT_READY로 알린다."""


class PlanError(RuntimeError):
    """재요청까지 했는데 쓸 수 있는 안이 하나도 없다."""


def _cfg() -> dict:
    return load_yaml("pipeline.yaml")["planner"]


@cache
def load_prompt(version: str) -> str:
    """prompts/<version>.md에서 표시 줄 뒤의 본문 (머리말의 출처·변경 고지는 보내지 않는다)."""
    path = Path(get_settings().config_dir).parent / "prompts" / f"{version}.md"
    text = path.read_text(encoding="utf-8")
    parts = re.split(rf"^{re.escape(PROMPT_MARK)}[ \t]*$", text, maxsplit=1, flags=re.M)
    if len(parts) != 2:
        raise ValueError(f"{path.name}: '{PROMPT_MARK}'만 있는 줄이 없음")
    return parts[1].strip()


# ───────────── 입력 정리 ─────────────


@dataclass
class _Context:
    original: TokenSet
    selection: Selection
    preset: PresetRange
    original_vector: StyleVector
    fixed: list[dict[TokenRole, str]]
    cause_ids: set[str]
    user_fixed_axes: set[str]
    pool: dict[str, dict]  # 소문자 family → fonts.yaml pool 항목
    payload: dict = field(default_factory=dict)  # LLM에 보내는 입력 (task 제외)


def _resolve_preset(selection: Selection, original_vector: StyleVector) -> PresetRange:
    """고른 프리셋, 없으면 추천 1순위 (FR-09). 여기에는 페이지 글이 없어 원본 팔레트 온도만으로 추천한다."""
    presets = load_presets()
    if selection.preset is not None:
        return presets[selection.preset]
    return recommend("", original_vector.temperature)[0].preset


def _fixed_axes(selection: Selection) -> set[str]:
    """프리셋 범위 검사에서 뺄 축. 사용자가 정한 값이 범위보다 우선한다 (pipeline._fixed_axes와 같은 규칙)."""
    axes: set[str] = set()
    if selection.color_fixed:
        axes |= {"accent_hue", "temperature"}
    if RefAttr.FONT in selection.reference_attrs:
        axes.add("font_class")
    if RefAttr.SHAPE in selection.reference_attrs:
        axes |= {"radius", "shadow"}
    return axes


def _user_cause_ids(selection: Selection) -> set[str]:
    ids = {"preset"}
    if selection.mood:
        ids.add("mood")
    if selection.main_color:
        ids.add("main_color")
    ids |= {f"reference.{a.value}" for a in selection.reference_attrs}
    return ids


def _palette_candidates(selection: Selection, original: TokenSet) -> list[dict[str, str]]:
    """색 역할 후보 (팔레트 엔진 #15: S01 밖, 본문 대비 통과). LLM은 써도 되고 방향에 맞게 바꿔도 된다."""
    locked = {r: t.value for r, t in original.tokens.items() if t.locked and r.value.startswith("color.")}
    brand = original.tokens.get(R.PRIMARY)
    try:
        palettes = variant_palettes(
            mood=selection.mood,
            main_color=selection.main_color,
            brand_color=brand.value if brand and not brand.locked else None,
            fixed=locked or None,
        )
    except ValueError:  # 원본 색을 해석할 수 없을 때. 후보 없이 LLM이 정한다
        return []
    return [{r.value: c for r, c in p.colors.items()} for p in palettes]


def _avoid() -> dict:
    signals = load_yaml("signals.yaml")["signals"]
    clusters = load_yaml("cliches.yaml")["clusters"]
    return {
        "signals": [{"id": sid, "name": s["name"]} for sid, s in signals.items() if _SIGNAL_ID.match(sid)],
        "cliches": [c["name"] for c in clusters.values()],
    }


def _context(
    diagnosis: Diagnosis,
    selection: Selection,
    original: TokenSet,
    dna: StyleDna | None,
    fixed: list[dict[TokenRole, str]] | None,
) -> _Context:
    vec = style_vector(original)
    preset = _resolve_preset(selection, vec)
    found = [s for s in diagnosis.signals if s.strength > 0]
    pool = {f["family"].lower(): f for f in load_yaml("fonts.yaml").get("pool") or []}
    ctx = _Context(
        original=original,
        selection=selection,
        preset=preset,
        original_vector=vec,
        fixed=list(fixed or []),
        cause_ids={s.id for s in found} | _user_cause_ids(selection),
        user_fixed_axes=_fixed_axes(selection) | user_axes(selection),
        pool=pool,
    )
    ctx.payload = {
        "roles": [r.value for r in TokenRole],
        "original": {r.value: {"value": t.value, "locked": t.locked} for r, t in original.tokens.items()},
        "diagnosis": [
            {"id": s.id, "name": s.name, "strength": round(s.strength, 2), "note": s.note} for s in found
        ],
        "selection": {
            "mood": selection.mood.value if selection.mood else None,
            "main_color": selection.main_color,
            "locked_colors": selection.locks.colors,
            "reference_attrs": [a.value for a in selection.reference_attrs],
        },
        "preset": {
            "id": preset.id.value,
            "name": preset.name,
            "description": preset.description,
            "accent_hue": preset.accent_hue.model_dump(exclude_defaults=True),
            "original_accent_hue": round(vec.accent_hue),
            "temperature": [t.value for t in preset.temperature],
            "font_class": [c.value for c in preset.font_class],
            "radius_grade": [int(g) for g in preset.radius],
            "shadow_grade": [int(g) for g in preset.shadow],
            "grades": "모서리 0(0~2px) 1(4~8px) 2(12px 이상), 그림자 0(없음) 1(약함, blur 12px 미만) 2(강함)",
        },
        "user_fixed_axes": sorted(ctx.user_fixed_axes),
        "reference_dna": dna.model_dump(mode="json", exclude={"confirmed_by_user"}) if dna else None,
        "font_pool": [
            {"family": f["family"], "class": f["class"], "width": f.get("width")} for f in pool.values()
        ],
        "palette_candidates": _palette_candidates(selection, original),
        "avoid": _avoid(),
        "cause_ids": sorted(ctx.cause_ids),
    }
    return ctx


# ───────────── 검사 ─────────────


@dataclass
class _Checked:
    variant: Variant | None
    errors: list[str]  # 안 전체를 다시 요청할 이유
    dropped: list[str]  # 버린 값 (기록용)


def _value(ctx: _Context, role: TokenRole, raw: object) -> str | None:
    """형식에 맞게 고친 값. 쓸 수 없으면 None."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    v = raw.strip()
    kind = role.value.split(".", 1)[0]
    if kind == "color":
        return to_hex(v)
    if kind == "font":
        fams = font_families(v)
        name = fams[0] if fams else v
        entry = ctx.pool.get(name.lower())
        if entry is not None:
            return f"{entry['family']}, {_GENERIC[entry['class']]}"
        orig = ctx.original.tokens.get(role)
        if orig is not None and font_families(orig.value)[:1] == [name]:
            return orig.value
        return None
    if kind == "radius":
        return v if _RADIUS.match(v) else None
    if kind == "shadow":
        return v if len(v) <= 120 and not _SHADOW_BAD.search(v) else None
    return None


def _causes(ctx: _Context, raw: object) -> list[Cause]:
    ids = [raw] if isinstance(raw, str) else raw if isinstance(raw, list) else []
    out = []
    for cid in ids:
        if not isinstance(cid, str) or cid not in ctx.cause_ids:
            continue
        kind = CauseType.SIGNAL if _SIGNAL_ID.match(cid) else CauseType.USER_CHOICE
        out.append(Cause(type=kind, id=cid))
    return out


def _merged(ctx: _Context, tokens: dict[TokenRole, str], fixed: dict[TokenRole, str]) -> TokenSet:
    out = dict(ctx.original.tokens)
    for role, value in {**tokens, **fixed}.items():
        base = out.get(role)
        out[role] = (
            base.model_copy(update={"value": value})
            if base
            else Token(role=role, type=_TYPES[role.value.split(".", 1)[0]], value=value)
        )
    return TokenSet(tokens=out)


def _check(ctx: _Context, raw: dict, label: str, pos: int) -> _Checked:
    """pos: 결과 목록에서 이 안의 자리 (참고 반영 고정 토큰 fixed[pos])."""
    errors: list[str] = []
    dropped: list[str] = []
    fixed = ctx.fixed[pos] if pos < len(ctx.fixed) else {}
    prob = raw.get("probability")
    if not isinstance(prob, (int, float)) or isinstance(prob, bool) or not 0 <= prob <= 1:
        errors.append("probability는 0~1 숫자")
    raw_tokens, raw_causes = raw.get("tokens"), raw.get("causes")
    if not isinstance(raw_tokens, dict) or not isinstance(raw_causes, dict):
        return _Checked(None, errors + ["tokens·causes는 객체"], dropped)

    tokens: dict[TokenRole, str] = {}
    causes: dict[TokenRole, list[Cause]] = {}
    for key, raw_value in raw_tokens.items():
        try:
            role = TokenRole(key)
        except ValueError:
            dropped.append(f"{key}: 모르는 역할")
            continue
        orig = ctx.original.tokens.get(role)
        if orig is not None and orig.locked:
            dropped.append(f"{key}: 잠근 토큰")
            continue
        if role in fixed:
            dropped.append(f"{key}: 참고 반영으로 고정된 토큰")
            continue
        value = _value(ctx, role, raw_value)
        if value is None:
            dropped.append(f"{key}: 쓸 수 없는 값 {raw_value!r}")
            continue
        cs = _causes(ctx, raw_causes.get(key))
        if not cs:
            dropped.append(f"{key}: 원인 없음")
            continue
        if orig is not None and orig.value == value:
            continue  # 바뀌지 않은 값
        tokens[role] = value
        causes[role] = cs

    if not tokens and not fixed:
        errors.append("바뀐 토큰이 없음")
    merged = _merged(ctx, tokens, fixed)
    errors += _contrast_errors(merged)
    errors += _preset_errors(ctx, merged)
    if errors:
        return _Checked(None, errors, dropped)
    return _Checked(Variant(label=label, probability=float(prob), tokens=tokens, causes=causes), [], dropped)


def _contrast_errors(tokens: TokenSet) -> list[str]:
    cfg = _cfg()
    out = []
    for fg, bg in cfg["contrast_pairs"]:
        a, b = tokens.tokens.get(R(fg)), tokens.tokens.get(R(bg))
        if a is None or b is None:
            continue
        try:
            ratio = contrast(a.value, b.value)
        except ValueError:
            continue
        if ratio < cfg["contrast_min"]:
            out.append(f"{fg}와 {bg} 대비 {ratio:.1f}:1 (최소 {cfg['contrast_min']}:1)")
    return out


def _preset_errors(ctx: _Context, tokens: TokenSet) -> list[str]:
    vec = style_vector(tokens)
    bad = [
        a
        for a in ctx.preset.violations(vec, ctx.original_vector.accent_hue)
        if a not in ctx.user_fixed_axes and a != "density"  # 여백 밀도는 MVP에서 토큰이 없다
    ]
    return [f"프리셋 '{ctx.preset.name}' 범위 밖: {', '.join(bad)}"] if bad else []


# ───────────── LLM 호출 ─────────────


def _parse(reply: str) -> list[dict]:
    """응답에서 JSON 객체를 꺼낸다. 코드 블록 표시나 앞뒤 설명이 붙어도 첫 { 부터 마지막 } 까지 본다."""
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("JSON 객체가 없음")
    data = json.loads(reply[start : end + 1])
    variants = data.get("variants") if isinstance(data, dict) else None
    if not isinstance(variants, list) or not all(isinstance(v, dict) for v in variants):
        raise ValueError("variants 목록이 없음")
    return variants


def _message(ctx: _Context, want: dict[str, int], keep: list[Variant], retry_axes, errors) -> str:
    """want: 뽑을 안 라벨 → 결과 자리."""
    task = {
        "labels": list(want),
        "keep": {v.label: {r.value: x for r, x in v.tokens.items()} for v in keep},
        "retry_axes": retry_axes or [],
        "fixed": {
            label: {r.value: v for r, v in ctx.fixed[pos].items()}
            for label, pos in want.items()
            if pos < len(ctx.fixed)
        },
        "previous_errors": {label: errs for label, errs in errors.items() if label in want},
    }
    return json.dumps({**ctx.payload, "task": task}, ensure_ascii=False)


def plan_tokens(
    diagnosis: Diagnosis,
    selection: Selection,
    original: TokenSet,
    dna: StyleDna | None = None,
    retry_axes: list[str] | None = None,
    *,
    fixed: list[dict[TokenRole, str]] | None = None,
    previous: TokenPlan | None = None,
    retry_variants: list[int] | None = None,
    client: LlmClient | None = None,
) -> TokenPlan:
    """3안(보수적·균형·과감)을 순서대로 돌려준다. 계약은 worker.pipeline 머리말 (#92).

    fixed: 안별 참고 반영 고정 토큰 (reference.blend.blend_variants). 이 값은 바꾸지 않고 나머지 축만 벌린다
    previous·retry_variants: 다시 뽑기. retry_variants(0부터) 안만 새로 뽑고 나머지는 previous 그대로 둔다.
        새 안은 남은 안과 retry_axes 축에서 달라야 한다. 다시 뽑기에 실패한 안은 직전 안을 그대로 둔다
    client: 테스트용. 없으면 공용 클라이언트(worker.llm.get_client)
    """
    client = client or get_client()
    if client is None:
        raise PlannerUnavailable(
            "LLM 설정이 없어 토큰 계획을 만들 수 없음 (LLM_PROVIDER·LLM_MODEL·LLM_API_KEY)"
        )
    cfg = _cfg()
    version = cfg["prompt"]
    system = load_prompt(version)
    ctx = _context(diagnosis, selection, original, dna, fixed)

    retrying = previous is not None and retry_variants is not None
    prev = list(previous.variants) if previous else []
    if retrying:  # 앞 회차에서 버린 안이 있으면 자리와 라벨이 어긋나므로 라벨은 직전 안에서 읽는다
        want = {prev[p].label: p for p in retry_variants or [] if 0 <= p < len(prev)}
        keep = [v for p, v in enumerate(prev) if p not in want.values()]
    else:
        want, keep = {label: pos for pos, label in enumerate(LABELS)}, []

    got: dict[str, Variant] = {}
    errors: dict[str, list[str]] = {}
    violations: list[str] = []
    for attempt in range(1 + cfg["max_retries"]):
        missing = {label: pos for label, pos in want.items() if label not in got}
        if not missing:
            break
        try:
            reply = client.complete(
                _message(ctx, missing, keep, retry_axes, errors),
                system=system,
                temperature=cfg["temperature"],
            )
            items = _parse(reply)
        except (LlmError, ValueError) as e:  # json.JSONDecodeError는 ValueError
            violations.append(f"{attempt + 1}회: {e}")
            errors = {label: [f"응답을 쓸 수 없음: {e}"] for label in missing}
            continue
        errors = {label: ["이 안이 응답에 없음"] for label in missing}
        for item in items:
            label = item.get("label")
            if label not in missing or label in got:
                continue
            checked = _check(ctx, item, label, missing[label])
            if checked.variant is not None:
                got[label] = checked.variant
                errors.pop(label, None)
            else:
                errors[label] = checked.errors
            violations += [f"{attempt + 1}회 {label}: {m}" for m in checked.errors + checked.dropped]

    if retrying:
        variants = [got.get(v.label, v) if p in want.values() else v for p, v in enumerate(prev)]
    else:
        variants = [got[label] for label in LABELS if label in got]
    if not variants:
        raise PlanError("토큰 계획 실패: 재요청 후에도 쓸 수 있는 안이 없음 — " + "; ".join(violations[-5:]))
    return TokenPlan(
        variants=variants, prompt_version=version, model_version=client.model_version, violations=violations
    )
