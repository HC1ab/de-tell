"""토큰 계획 (#26). 실제 LLM 없이 가짜 클라이언트로 검사·재요청·다시 뽑기를 본다."""

from __future__ import annotations

import contextlib
import json
import re

import pytest

from worker.contracts.diagnosis import Diagnosis, FixGroup, Grade, PatternLevel, SignalScore
from worker.contracts.selection import Locks, Preset, Selection
from worker.contracts.style import Temperature
from worker.contracts.tokens import CauseType, Token, TokenPlan, TokenRole, TokenSet
from worker.planner import plan as planner
from worker.planner.plan import PlanError, PlannerUnavailable, load_prompt, plan_tokens

R = TokenRole


def _tok(role: TokenRole, value: str, kind: str, locked: bool = False) -> Token:
    return Token(role=role, type=kind, value=value, selectors=[".x"], locked=locked)


ORIGINAL = TokenSet(
    tokens={
        R.PRIMARY: _tok(R.PRIMARY, "#6366f1", "color"),
        R.ACCENT: _tok(R.ACCENT, "#8b5cf6", "color"),
        R.BACKGROUND: _tok(R.BACKGROUND, "#ffffff", "color"),
        R.TEXT: _tok(R.TEXT, "#111827", "color"),
        R.FONT_HEADING: _tok(R.FONT_HEADING, "Inter, sans-serif", "fontFamily"),
        R.FONT_BODY: _tok(R.FONT_BODY, "Inter, sans-serif", "fontFamily"),
        R.RADIUS_CARD: _tok(R.RADIUS_CARD, "12px", "dimension"),
        R.SHADOW_CARD: _tok(R.SHADOW_CARD, "0 10px 30px rgba(99,102,241,.4)", "shadow"),
    }
)

DIAG = Diagnosis(
    total_score=40,
    removable_score=30,
    pattern_count=2,
    pattern_level=PatternLevel.MEDIUM,
    signals=[
        SignalScore(
            id="S01", name="보라·인디고 주색", area="color", grade=Grade.P0, weight=10,
            group=FixGroup.REMOVABLE, strength=0.8, score=8,
        ),
        SignalScore(
            id="S05", name="기본 글꼴만", area="font", grade=Grade.P0, weight=8,
            group=FixGroup.REMOVABLE, strength=1.0, score=8,
        ),
        SignalScore(
            id="S09", name="가운데 히어로", area="layout", grade=Grade.P0, weight=6,
            group=FixGroup.REMOVABLE, strength=0.0, score=0,
        ),
    ],
)  # fmt: skip

# 따뜻한 동네 가게: 강조 색상각 20~100, 온도 따뜻함, 글꼴 sans·serif·handwriting, 모서리 1~2, 그림자 0~1
SEL = Selection(preset=Preset.LOCAL_SHOP)


def _variant(label: str, prob: float = 0.3, **over) -> dict:
    tokens = {
        "color.primary": "#b4532a",
        "color.accent": "#d08a2e",
        "color.background": "#fbf6ef",
        "color.text": "#2b2118",
        "font.heading": "Gowun Batang",
        "font.body": "Gowun Dodum",
        "radius.card": "8px",
        "shadow.card": "none",
    }
    causes = {
        "color.primary": ["S01"],
        "color.accent": ["S01", "preset"],
        "color.background": ["preset"],
        "color.text": ["preset"],
        "font.heading": ["S05"],
        "font.body": ["S05"],
        "radius.card": ["preset"],
        "shadow.card": ["preset"],
    }
    tokens.update(over.pop("tokens", {}))
    causes.update(over.pop("causes", {}))
    return {
        "label": label,
        "probability": prob,
        "generic": "g",
        "revision": "r",
        "tokens": tokens,
        "causes": causes,
    }


def _reply(*variants: dict) -> str:
    return json.dumps({"variants": list(variants)}, ensure_ascii=False)


class FakeClient:
    model_version = "fake/m1"

    def __init__(self, *replies: str):
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete(self, prompt, *, images=(), system=None, temperature=1.0):
        self.calls.append({"prompt": json.loads(prompt), "system": system, "temperature": temperature})
        return self.replies.pop(0)


ALL3 = _reply(_variant("conservative", 0.6), _variant("balanced", 0.3), _variant("bold", 0.1))


def test_three_variants_with_versions_and_causes():
    client = FakeClient("```json\n" + ALL3 + "\n```")
    plan = plan_tokens(DIAG, SEL, ORIGINAL, client=client)
    assert [v.label for v in plan.variants] == ["conservative", "balanced", "bold"]
    assert plan.prompt_version == planner._cfg()["prompt"] and plan.model_version == "fake/m1"
    assert plan.violations == []
    v = plan.variants[0]
    assert v.tokens[R.FONT_HEADING] == "Gowun Batang, serif"  # 대체 글꼴을 붙여 CSS 값으로
    assert v.causes[R.PRIMARY][0].type == CauseType.SIGNAL
    assert v.causes[R.BACKGROUND][0].type == CauseType.USER_CHOICE
    assert len(client.calls) == 1


def test_request_carries_inputs_and_prompt():
    client = FakeClient(ALL3)
    plan_tokens(DIAG, SEL, ORIGINAL, client=client)
    call = client.calls[0]
    p = call["prompt"]
    assert p["task"]["labels"] == ["conservative", "balanced", "bold"]
    assert [d["id"] for d in p["diagnosis"]] == ["S01", "S05"]  # 강도 0인 신호는 빼고
    assert set(p["cause_ids"]) == {"S01", "S05", "preset"}
    assert {x["id"] for x in p["presets"].values()} == {"local_shop"} and p["preset_chosen_by_user"]
    assert set(p["palette_candidates"]) == set(p["presets"]) and p["font_pool"] and p["avoid"]["cliches"]
    assert call["system"] == load_prompt(planner._cfg()["prompt"])
    assert p["cause_names"] == {
        "S01": "보라·인디고 주색",
        "S05": "기본 글꼴만",
        "preset": p["cause_names"]["preset"],
    }


@pytest.mark.parametrize("version", ["token_plan.v1", "token_plan.v2", "token_plan.v3"])
def test_prompt_has_no_concrete_color_or_font_examples(version):
    """9절: 프롬프트 본문에 구체 색값·글꼴명 예시를 넣지 않는다 (입력 데이터로만)."""
    body = load_prompt(version)
    assert not re.search(r"#[0-9a-fA-F]{6}\b|rgba?\(|oklch\(", body)
    fonts = [f["family"] for f in planner.load_yaml("fonts.yaml")["pool"]] + [
        "Inter",
        "Pretendard",
        "Fraunces",
    ]
    assert not [f for f in fonts if f in body]


@pytest.mark.parametrize("version", ["token_plan.v1", "token_plan.v2", "token_plan.v3"])
def test_prompt_file_keeps_license_notice(version):
    text = (planner.get_settings().config_dir.parent / "prompts" / f"{version}.md").read_text(
        encoding="utf-8"
    )
    assert "Apache License 2.0" in text and "바꾼 점" in text


def test_bad_values_are_dropped_not_the_variant():
    locked = ORIGINAL.model_copy(deep=True)
    locked.tokens[R.ACCENT].locked = True
    bad = _variant(
        "conservative",
        tokens={
            "color.accent": "#00ff00",
            "font.body": "Comic Sans",
            "radius.button": "1em",
            "color.nope": "#000",
        },
        causes={"color.text": []},
    )
    client = FakeClient(_reply(bad, _variant("balanced"), _variant("bold")))
    sel = Selection(
        preset=Preset.LOCAL_SHOP, locks=Locks(colors=["#8b5cf6"])
    )  # 잠근 색은 범위 검사에서 빠진다
    plan = plan_tokens(DIAG, sel, locked, client=client)
    v = plan.variants[0]
    assert R.ACCENT not in v.tokens  # 잠근 토큰
    assert R.FONT_BODY not in v.tokens  # 글꼴 풀 밖
    assert R.RADIUS_BUTTON not in v.tokens  # 형식
    assert R.TEXT not in v.tokens  # 원인 없음
    assert v.tokens[R.PRIMARY] == "#b4532a"
    assert any("잠근 토큰" in m for m in plan.violations)


def test_unknown_cause_ids_are_dropped():
    v = _variant("conservative", causes={"radius.card": ["S09"], "font.body": ["mood"]})
    plan = plan_tokens(
        DIAG, SEL, ORIGINAL, client=FakeClient(_reply(v, _variant("balanced"), _variant("bold")))
    )
    tokens = plan.variants[0].tokens
    assert R.RADIUS_CARD not in tokens and R.FONT_BODY not in tokens  # 강도 0인 S09, 고르지 않은 mood


def test_invalid_json_is_retried_with_errors():
    client = FakeClient("미안해요, JSON을 못 만들었어요", ALL3)
    plan = plan_tokens(DIAG, SEL, ORIGINAL, client=client)
    assert len(plan.variants) == 3 and len(client.calls) == 2
    assert client.calls[1]["prompt"]["task"]["previous_errors"]["bold"]
    assert plan.violations and plan.violations[0].startswith("1회")


def test_only_failing_variant_is_requested_again():
    low = _variant("bold", tokens={"color.text": "#d9d2c5"})  # 배경과 대비 미달
    client = FakeClient(_reply(_variant("conservative"), _variant("balanced"), low), _reply(_variant("bold")))
    plan = plan_tokens(DIAG, SEL, ORIGINAL, client=client)
    assert client.calls[1]["prompt"]["task"]["labels"] == ["bold"]
    assert "대비" in client.calls[1]["prompt"]["task"]["previous_errors"]["bold"][0]
    assert [v.label for v in plan.variants] == ["conservative", "balanced", "bold"]


def test_variant_dropped_after_two_retries():
    serif_bold = _variant("bold", tokens={"font.heading": "Black Han Sans"})  # display: 프리셋 밖
    client = FakeClient(
        _reply(_variant("conservative"), _variant("balanced"), serif_bold),
        _reply(serif_bold),
        _reply(serif_bold),
    )
    plan = plan_tokens(DIAG, SEL, ORIGINAL, client=client)
    assert len(client.calls) == 3  # 첫 요청 + 재요청 2회
    assert [v.label for v in plan.variants] == ["conservative", "balanced"]
    assert any("프리셋" in m and "font_class" in m for m in plan.violations)


def test_no_usable_variant_raises():
    junk = "{}"
    with pytest.raises(PlanError):
        plan_tokens(DIAG, SEL, ORIGINAL, client=FakeClient(junk, junk, junk))


def test_no_llm_config_is_not_ready(monkeypatch):
    monkeypatch.setattr(planner, "get_client", lambda: None)
    with pytest.raises(PlannerUnavailable) as e:
        plan_tokens(DIAG, SEL, ORIGINAL)
    assert isinstance(e.value, NotImplementedError)  # tasks가 NOT_READY로 알린다


def test_fixed_tokens_are_not_taken_from_llm():
    fixed = [{R.ACCENT: "#c2410c"}, {}, {}]
    client = FakeClient(ALL3)
    plan = plan_tokens(DIAG, SEL, ORIGINAL, fixed=fixed, client=client)
    assert R.ACCENT not in plan.variants[0].tokens and R.ACCENT in plan.variants[1].tokens
    assert client.calls[0]["prompt"]["task"]["fixed"]["conservative"] == {"color.accent": "#c2410c"}


def test_retry_keeps_other_variants():
    previous = plan_tokens(DIAG, SEL, ORIGINAL, client=FakeClient(ALL3))
    new_bold = _variant("bold", tokens={"radius.card": "16px"})
    client = FakeClient(_reply(new_bold))
    plan = plan_tokens(
        DIAG, SEL, ORIGINAL, retry_axes=["radius"], previous=previous, retry_variants=[2], client=client
    )
    task = client.calls[0]["prompt"]["task"]
    assert task["labels"] == ["bold"] and set(task["keep"]) == {"conservative", "balanced"}
    assert task["retry_axes"] == ["radius"]
    assert plan.variants[:2] == previous.variants[:2]
    assert plan.variants[2].tokens[R.RADIUS_CARD] == "16px"


def test_failed_retry_keeps_previous_variant():
    previous = TokenPlan.model_validate(
        plan_tokens(DIAG, SEL, ORIGINAL, client=FakeClient(ALL3)).model_dump()
    )
    junk = "{}"
    plan = plan_tokens(
        DIAG, SEL, ORIGINAL, previous=previous, retry_variants=[1], client=FakeClient(junk, junk, junk)
    )
    assert plan.variants == previous.variants and plan.violations


def test_locked_color_selection_skips_hue_range():
    """색을 고정하면 사용자 값이 프리셋 범위보다 우선한다 (accent_hue·temperature 검사 제외)."""
    sel = Selection(preset=Preset.LOCAL_SHOP, locks=Locks(colors=["#2563eb"]), main_color="#2563eb")
    blue = _variant("conservative", tokens={"color.accent": "#2563eb", "color.primary": "#1e40af"},
                    causes={"color.accent": ["main_color"], "color.primary": ["main_color"]})  # fmt: skip
    plan = plan_tokens(
        DIAG, sel, ORIGINAL, client=FakeClient(_reply(blue, _variant("balanced"), _variant("bold")))
    )
    assert plan.variants[0].tokens[R.ACCENT] == "#2563eb"


# ── 강조색 범위·후보·재요청 안내 (#40) ──


def test_accent_range_sent_as_degrees_and_names():
    client = FakeClient(ALL3)
    plan_tokens(DIAG, SEL, ORIGINAL, client=client)
    acc = client.calls[0]["prompt"]["presets"]["conservative"]["accent_hue"]
    assert acc["allowed_degrees"] == [[20, 100]]  # 따뜻한 동네 가게
    assert "주황·갈색" in acc["allowed_names"] and "하늘색" not in acc["allowed_names"]


def test_palette_candidates_accent_inside_preset_range():
    client = FakeClient(ALL3)
    plan_tokens(DIAG, SEL, ORIGINAL, client=client)
    cands = client.calls[0]["prompt"]["palette_candidates"]
    hues = [planner.oklch_raw(c["color.accent"])[2] for c in cands.values()]
    assert hues and all(20 <= h <= 100 for h in hues)
    assert len({round(h) for h in hues}) == len(hues)  # 후보끼리 구간 안에서 벌린다


def _accent_violations(original: TokenSet, accent: str, primary: str) -> list[str]:
    """테크 미니멀(원본 ±25°)에서 이 강조색을 낸 안이 accent_hue로 걸린 기록 (다른 축 위반은 상관없음)."""
    v = _variant("conservative", tokens={"color.accent": accent, "color.primary": primary})
    reply = _reply(v, {**v, "label": "balanced"}, {**v, "label": "bold"})
    try:
        plan = plan_tokens(
            DIAG, Selection(preset=Preset.TECH_MINIMAL), original, client=FakeClient(reply, reply, reply)
        )
        violations = plan.violations
    except PlanError as e:
        violations = [str(e)]
    return [m for m in violations if "accent_hue" in m]


def test_purple_original_has_no_relative_anchor():
    """원본 강조색이 보라(S01)면 '원본 ±N°' 프리셋이 보라 근처를 강요하지 않는다."""
    assert _accent_violations(ORIGINAL, "#14b8a6", "#0f766e") == []
    client = FakeClient(ALL3, ALL3, ALL3)
    with pytest.raises(PlanError):  # ALL3은 테크 미니멀의 다른 축(글꼴·온도)에 걸린다. 입력만 본다
        plan_tokens(DIAG, Selection(preset=Preset.TECH_MINIMAL), ORIGINAL, client=client)
    assert client.calls[0]["prompt"]["presets"]["conservative"]["accent_hue"]["allowed"] == "제한 없음"


def test_non_purple_original_keeps_relative_anchor():
    green = ORIGINAL.model_copy(deep=True)
    green.tokens[R.ACCENT].value = "#16a34a"
    green.tokens[R.PRIMARY].value = "#15803d"
    assert _accent_violations(green, "#2563eb", "#1d4ed8")  # 초록 원본 ±25° 밖의 파랑


def test_retry_tells_dropped_values():
    """값이 빠져 안이 버려지면 그 이유(원인 없음 등)도 다시 요청할 때 알린다."""
    dark = _variant(
        "conservative",
        tokens={"color.background": "#101418", "color.text": "#f4efe6"},
        causes={"color.text": ["S04"]},  # 진단되지 않은 신호 → 글자색이 빠지고 대비 미달
    )
    client = FakeClient(_reply(dark, _variant("balanced"), _variant("bold")), ALL3)
    plan_tokens(DIAG, SEL, ORIGINAL, client=client)
    errs = client.calls[1]["prompt"]["task"]["previous_errors"]["conservative"]
    assert any("대비" in e for e in errs) and any("color.text: 원인 없음" in e for e in errs)


# ── 안마다 다른 추천 프리셋 (#40, 다양성 가드) ──


def test_without_chosen_preset_each_variant_gets_next_recommendation():
    client = FakeClient(ALL3, ALL3, ALL3)
    with contextlib.suppress(PlanError):  # ALL3은 안별 프리셋 일부에 걸린다. 입력만 본다
        plan_tokens(DIAG, Selection(), ORIGINAL, client=client)
    p = client.calls[0]["prompt"]
    temp = planner.style_vector(ORIGINAL).temperature
    ranked = [r.preset for r in planner.recommend("", temp)]
    fits = [
        x.id.value for x in ranked if temp in x.temperature
    ]  # 원본 온도를 허용하는 프리셋만, 모자라면 돌려 쓴다
    assert [p["presets"][label]["id"] for label in planner.LABELS] == [fits[i % len(fits)] for i in range(3)]
    assert len({p["presets"][label]["id"] for label in planner.LABELS}) >= 2
    assert not p["preset_chosen_by_user"]
    for label, cand in p["palette_candidates"].items():  # 후보 강조색은 그 안의 프리셋 계열 안
        allowed = p["presets"][label]["accent_hue"].get("allowed_degrees")
        h = planner.oklch_raw(cand["color.accent"])[2]
        assert allowed is None or any(
            lo <= h <= hi if lo <= hi else (h >= lo or h <= hi) for lo, hi in allowed
        )


def test_each_variant_is_checked_against_its_own_preset():
    """같은 값이라도 자기 안의 프리셋 범위면 통과, 다른 안의 프리셋 범위 밖이면 그 안만 다시 요청한다."""
    sel = Selection()
    vec = planner.style_vector(ORIGINAL)
    presets = planner._resolve_presets(sel, vec)
    ctx = planner._context(DIAG, sel, ORIGINAL, None, None)
    # 따뜻한 팔레트 + sans + 각진 모서리: 브루탈리즘(온도 무관)은 통과, 테크 미니멀(neutral·cool)은 아님
    tokens = {**_variant("conservative")["tokens"], "font.heading": "IBM Plex Sans KR", "radius.card": "0px"}
    merged = planner._merged(ctx, {R(k): x for k, x in tokens.items()}, {})
    verdicts = {label: not planner._preset_errors(ctx, merged, label) for label in planner.LABELS}
    assert [presets[label].id.value for label in planner.LABELS] == [
        "tech_minimal",
        "brutalism",
        "tech_minimal",
    ]
    assert verdicts == {"conservative": False, "balanced": True, "bold": False}
    # 돌려 쓴 테크 미니멀은 모서리 등급을 나눠 받는다 (강조색만 달라서는 다양성 거리가 모자람)
    assert [int(g) for g in presets["conservative"].radius] == [0]
    assert [int(g) for g in presets["bold"].radius] == [1]


def test_roles_missing_on_page_are_dropped_and_primary_is_accent():
    """원본에 없는 역할은 패치가 바꿀 곳이 없다. 강조색이 없는 페이지는 주색이 강조색 역할."""
    no_accent = ORIGINAL.model_copy(deep=True)
    del no_accent.tokens[R.ACCENT]
    client = FakeClient(ALL3, ALL3, ALL3)
    with contextlib.suppress(PlanError):
        plan = plan_tokens(DIAG, SEL, no_accent, client=client)
        assert all(R.ACCENT not in v.tokens for v in plan.variants)
    p = client.calls[0]["prompt"]
    assert "color.accent" not in p["roles"] and p["accent_role"] == "color.primary"
    assert all("color.accent" not in c for c in p["palette_candidates"].values())


def test_candidate_accents_are_spread_between_variants():
    """브랜드색에서 만든 후보가 3안 모두 같은 색이어도 안끼리 색상각을 벌려 준다."""
    same = {"color.primary": "#b4532a"}
    out = planner._fit_accents([same, same, same], [[(20.0, 100.0)]] * 3, R.PRIMARY)
    colors = [c["color.primary"] for c in out]
    assert all(20 <= planner.oklch_raw(c)[2] <= 100 for c in colors)
    need = planner.load_yaml("guards.yaml")["diversity"]["accent_delta_e_min"]  # 다양성 가드와 같은 잣대
    assert min(planner.delta_e(a, b) for i, a in enumerate(colors) for b in colors[i + 1 :]) >= need


def test_candidate_accents_skip_purple_when_any_hue():
    blue = {"color.accent": "#2563eb"}
    out = planner._fit_accents([blue, blue, blue], [None] * 3)
    s01 = planner.load_yaml("signals.yaml")["signals"]["S01"]["params"]
    assert not any(s01["hue_min"] <= planner.oklch_raw(c["color.accent"])[2] <= s01["hue_max"] for c in out)


def test_candidate_neutrals_follow_variant_preset_temperature():
    """후보 중립색의 색조를 그 안의 프리셋 온도에 맞춰 준다 (모델이 후보 중립색을 거의 그대로 쓴다)."""
    # 초록 주색 + 회청색 바탕이라 neutral. 손맛 핸드메이드(warm만) 안의 후보로 주면 바탕·면을 따뜻하게 물들인다
    cand = {"color.primary": "#4f7f5a", "color.accent": "#4f7f5a", "color.background": "#f2f5f8",
            "color.text": "#1c1f22"}  # fmt: skip
    assert planner._temperature_of(ORIGINAL, cand) == Temperature.NEUTRAL
    out = planner._fit_temperature(ORIGINAL, cand, [Temperature.WARM])
    assert planner._temperature_of(ORIGINAL, out) == Temperature.WARM
    assert out["color.background"] != cand["color.background"]
    assert {k: out[k] for k in ("color.primary", "color.accent")} == {  # 주색·강조색은 건드리지 않는다
        k: cand[k] for k in ("color.primary", "color.accent")
    }
    assert planner._fit_temperature(ORIGINAL, cand, [Temperature.NEUTRAL]) == cand  # 이미 맞으면 그대로
