from worker.contracts.selection import Locks, RefAttr, Selection
from worker.contracts.tokens import Token, TokenRole, TokenSet
from worker.guards.cliche import check_cliche, evaluate

_TYPES = {"color": "color", "font": "fontFamily", "radius": "dimension", "shadow": "shadow"}


def _tokens(values: dict[str, str]) -> TokenSet:
    return TokenSet(
        tokens={
            TokenRole(k): Token(role=TokenRole(k), type=_TYPES[k.split(".")[0]], value=v)
            for k, v in values.items()
        }
    )


CREAM = {
    "color.background": "#F3F0E8",
    "color.accent": "#D5754F",
    "color.text": "#1f1d1a",
    "font.heading": '"Instrument Serif", serif',
    "font.body": '"Gowun Dodum", sans-serif',
}


def test_cream_serif_terracotta_hits():
    r = check_cliche(_tokens(CREAM), Selection())
    assert not r.passed
    assert any("크림" in reason for reason in r.reasons)
    # 템플릿 제목 글꼴(Instrument Serif)도 함께 걸린다
    assert {"temperature", "font_class", "accent_hue"} <= set(r.retry_axes)
    assert r.details["score"] > 10 and not r.details["score_ok"]


def test_template_heading_font_only_retries_font():
    r = check_cliche(
        _tokens({"font.heading": "Space Grotesk, sans-serif", "color.accent": "#2563eb"}), Selection()
    )
    assert not r.passed and r.retry_axes == ["font_class"]


def test_clean_tokens_pass():
    tokens = _tokens(
        {
            "color.background": "#fbfaf7",
            "color.primary": "#1f6f5c",
            "color.accent": "#b4481f",
            "font.heading": '"Gowun Batang", serif',
            "font.body": '"IBM Plex Sans KR", sans-serif',
            "radius.card": "6px",
            "radius.button": "4px",
            "shadow.card": "none",
        }
    )
    r = check_cliche(tokens, Selection())
    assert r.passed, r.reasons
    assert r.retry_axes == []


def test_black_neon():
    r = check_cliche(_tokens({"color.background": "#0a0a0a", "color.accent": "#39ff14"}), Selection())
    assert not r.passed and "accent_hue" in r.retry_axes


def test_uniform_gray_shadow_cards():
    tokens = _tokens(
        {"radius.card": "12px", "radius.button": "12px", "shadow.card": "0 1px 3px rgba(0, 0, 0, 0.1)"}
    )
    r = check_cliche(tokens, Selection())
    assert not r.passed and set(r.retry_axes) == {"radius", "shadow"}
    # 모서리를 버튼과 카드에서 다르게 하면 해당하지 않는다
    tokens.tokens[TokenRole.RADIUS_BUTTON] = tokens.tokens[TokenRole.RADIUS_BUTTON].model_copy(
        update={"value": "4px"}
    )
    assert check_cliche(tokens, Selection()).passed


def test_user_chosen_color_is_exempt():
    # 사용자가 테라코타를 메인 색으로 직접 고름 → 색 축은 다시 뽑지 않고 글꼴만
    sel = Selection(main_color="#D5754F")
    r = check_cliche(_tokens(CREAM), sel)
    assert not r.passed
    assert "accent_hue" not in r.retry_axes and "temperature" not in r.retry_axes
    assert "font_class" in r.retry_axes


def test_cluster_entirely_from_user_choice_passes():
    # 참고 디자인 글꼴을 고른 경우 템플릿 제목 글꼴은 예외
    sel = Selection(reference_attrs=[RefAttr.FONT], reference_strength=60)
    r = check_cliche(_tokens({"font.heading": "Syne, sans-serif"}), sel)
    assert r.passed
    assert r.details["exempt"][0]["id"] == "template_heading_font"


def test_locked_color_counts_as_user_choice():
    sel = Selection(locks=Locks(colors=["#0a0a0a", "#39ff14"]))
    assert check_cliche(_tokens({"color.background": "#0a0a0a", "color.accent": "#39ff14"}), sel).passed


def test_partial_match_scores():
    # 크림 배경 + 세리프 제목, 강조색은 다름 → 2/3 일치, 해당은 아님
    tokens = _tokens({**CREAM, "color.accent": "#1d4ed8", "font.heading": '"Gowun Batang", serif'})
    m = {c.id: c for c in evaluate(tokens)}["cream_serif_terracotta"]
    assert (m.matched, m.total, m.hit) == (2, 3, False)
    assert m.score == round(20 * 2 / 3, 1)
    assert check_cliche(tokens, Selection()).passed


def test_untokenizable_clusters_are_skipped():
    assert "eyebrow_meta_arrow" not in {c.id for c in evaluate(_tokens({}))}
