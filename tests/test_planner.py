"""토큰 계획 (#26). 실제 LLM 없이 가짜 클라이언트로 검사·재요청·다시 뽑기를 본다."""

from __future__ import annotations

import json
import re

import pytest

from worker.contracts.diagnosis import Diagnosis, FixGroup, Grade, PatternLevel, SignalScore
from worker.contracts.selection import Locks, Preset, Selection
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
    assert plan.prompt_version == "token_plan.v1" and plan.model_version == "fake/m1"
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
    assert p["preset"]["id"] == "local_shop"
    assert p["palette_candidates"] and p["font_pool"] and p["avoid"]["cliches"]
    assert call["system"] == load_prompt("token_plan.v1")


def test_prompt_has_no_concrete_color_or_font_examples():
    """9절: 프롬프트 본문에 구체 색값·글꼴명 예시를 넣지 않는다 (입력 데이터로만)."""
    body = load_prompt("token_plan.v1")
    assert not re.search(r"#[0-9a-fA-F]{6}\b|rgba?\(|oklch\(", body)
    fonts = [f["family"] for f in planner.load_yaml("fonts.yaml")["pool"]] + [
        "Inter",
        "Pretendard",
        "Fraunces",
    ]
    assert not [f for f in fonts if f in body]


def test_prompt_file_keeps_license_notice():
    text = (planner.get_settings().config_dir.parent / "prompts" / "token_plan.v1.md").read_text(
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
