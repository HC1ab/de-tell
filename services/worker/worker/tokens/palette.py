"""역할 팔레트 엔진 (OKLCH). 담당: #15

시드 색(메인 색·브랜드색·무드 칩)에서 색 역할 토큰 7개를 만든다 (PRD 8절 S01·S04 규칙, 10.1절, FR-08).

    주색·강조색 (색 2) + 배경·면·글자 (중립 3) + 보조 글자·테두리 (중립에서 파생 2)

- 시드 우선순위: 메인 색 직접 입력(고정) > 브랜드색 > 무드 기본 색상각 > default_mood
- 무드는 주색 색상각·밝기·채도 범위와 강조색 위치, 중립색 물들임 정도를 정한다 (config/palette.yaml)
- 주색·강조색은 S01(보라·인디고) 범위 밖으로 민다. 사용자가 고른 메인 색과 잠근 색은 그대로 둔다
- 중립색은 주색 쪽으로 살짝 물들인다. 순수 검정·흰색은 쓰지 않는다 (S04 규칙)
- 대비 보정: contrast 목록의 쌍을 맞출 때까지 고정되지 않은 쪽 밝기만 옮긴다 (색상각·채도 유지).
  사용자가 고정한 주색은 배경 대비를 요구하지 않고(바탕을 뒤집지 않으려고), 버튼 글자(on-primary)와 링크(link)
  색을 따로 만들어 4.5:1을 맞춘다. 그래도 맞출 수 없으면 어두운 바탕으로 다시 만든다 (scheme=None일 때)
- 3안: variant_palettes가 강조색 CIEDE2000 차이(guards.yaml)를 넘을 때까지 강조 색상각을 돌린다

토큰 계획(#26)은 이 결과를 안별 색 토큰 후보로 쓰고, 수정 규칙(#38)은 S01·S04 교체 색으로 쓴다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from coloraide import Color

from worker.contracts.selection import Mood
from worker.contracts.tokens import TokenRole
from worker.utils.color import contrast, delta_e, to_hex
from worker.utils.config import load_yaml
from worker.utils.style_axes import hue_distance, oklch_raw

R = TokenRole
SCHEMES = ("light", "dark")
_SCHEME_KEYS = {
    R.BACKGROUND: "background",
    R.SURFACE: "surface",
    R.BORDER: "border",
    R.TEXT_MUTED: "text_muted",
    R.TEXT: "text",
}


@dataclass(frozen=True)
class ContrastCheck:
    fg: str  # 역할 토큰 값(color.text) 또는 파생 색 이름(on-primary·link)
    bg: str
    ratio: float
    minimum: float

    @property
    def passed(self) -> bool:
        return self.ratio >= self.minimum


@dataclass
class Palette:
    colors: dict[TokenRole, str]  # 역할 → #rrggbb
    scheme: str  # light · dark
    mood: Mood | None
    fixed: set[TokenRole] = field(default_factory=set)  # 메인 색·잠금으로 바꾸지 않은 역할
    derived: dict[str, str] = field(default_factory=dict)  # on-primary(버튼 글자)·link(링크 글자)
    checks: list[ContrastCheck] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # 보정·이동 기록 (변경 원인 설명용)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    def worst(self) -> ContrastCheck | None:
        return min(self.checks, key=lambda c: c.ratio / c.minimum, default=None)


def _cfg() -> dict:
    return load_yaml("palette.yaml")


def _hex(l: float, c: float, h: float) -> str:  # noqa: E741
    return (
        Color("oklch", [min(max(l, 0.0), 1.0), max(c, 0.0), h % 360])
        .convert("srgb")
        .fit(method="oklch-chroma")
        .to_string(hex=True)
    )


def _lch(css: str) -> tuple[float, float, float]:
    o = oklch_raw(css)
    if o is None:
        raise ValueError(f"색을 해석할 수 없음: {css!r}")
    return o[0], o[1], o[2] if o[2] is not None else 0.0


def _clamp(v: float, lo_hi: list[float]) -> float:
    return min(max(v, lo_hi[0]), lo_hi[1])


def _mid(lo_hi: list[float]) -> float:
    return (lo_hi[0] + lo_hi[1]) / 2


def _in_range(h: float, lo: float, hi: float) -> bool:
    return lo <= h <= hi if lo <= hi else (h >= lo or h <= hi)


def _project_hue(h: float, ranges: list[list[float]]) -> float:
    """색상각이 범위 밖이면 가장 가까운 경계로."""
    if any(_in_range(h, lo, hi) for lo, hi in ranges):
        return h
    edges = [e for lo, hi in ranges for e in (lo, hi)]
    return min(edges, key=lambda e: hue_distance(h, e)) % 360


def _avoid_s01(h: float, c: float) -> float:
    """보라·인디고(S01) 범위면 가까운 경계 밖으로 민다."""
    p = load_yaml("signals.yaml")["signals"]["S01"]["params"]
    if c < p["chroma_min"] or not _in_range(h, p["hue_min"], p["hue_max"]):
        return h
    margin = _cfg()["s01_margin_deg"]
    lo, hi = p["hue_min"] - margin, p["hue_max"] + margin
    return (lo if hue_distance(h, p["hue_min"]) <= hue_distance(h, p["hue_max"]) else hi) % 360


def _move_lightness(color: str, other: str, minimum: float, l_range: list[float]) -> str | None:
    """color의 밝기만 other에서 멀어지는 쪽으로 옮겨 대비를 맞춘다. 가장 적게 옮긴 색, 못 맞추면 None."""
    l, c, h = _lch(color)  # noqa: E741
    end = l_range[1] if l >= _lch(other)[0] else l_range[0]
    if contrast(_hex(end, c, h), other) < minimum:
        return None
    lo, hi = l, end  # lo는 실패 쪽, hi는 통과 쪽
    for _ in range(24):
        mid = (lo + hi) / 2
        if contrast(_hex(mid, c, h), other) >= minimum:
            hi = mid
        else:
            lo = mid
    return _hex(hi, c, h)


def _mood_cfg(mood: Mood | str | None) -> tuple[Mood | None, dict]:
    cfg = _cfg()
    key = Mood(mood) if mood else None
    return key, cfg["moods"][(key or Mood(cfg["default_mood"])).value]


def _seed_colors(
    mood: Mood | None,
    m: dict,
    seed: str | None,
    primary_fixed: bool,
    variant: int,
    accent_rotation: float,
) -> tuple[str, str, float, list[str]]:
    """(주색, 강조색, 중립 색상각, 기록)."""
    notes: list[str] = []
    if seed is not None:
        l, c, h = _lch(seed)  # noqa: E741
        if c < 0.02:  # 무채색 시드는 색상각이 없어 무드 기본값을 쓴다
            h = m["hue_default"]
    else:
        l, c, h = _mid(m["primary"]["l"]), _mid(m["primary"]["c"]), m["hue_default"]  # noqa: E741

    if primary_fixed:
        primary = to_hex(seed)
    else:
        if mood is not None:  # 무드를 고르면 그 범위 안으로. 무드 없이 브랜드색만 있으면 브랜드색 그대로
            h2 = _project_hue(h, m["hues"])
            if seed is not None and h2 != h:
                notes.append(f"주색 색상각 {h:.0f}° → {h2:.0f}° (무드 범위)")
            h, l, c = h2, _clamp(l, m["primary"]["l"]), _clamp(c, m["primary"]["c"])  # noqa: E741
        h2 = _avoid_s01(h, c)
        if h2 != h:
            notes.append(f"주색 색상각 {h:.0f}° → {h2:.0f}° (보라·인디고 피함)")
        h = h2
        primary = _hex(l, c, h)

    a = m["accent"]
    offsets = a["offsets"]
    ac = _mid(a["c"])
    ah = _avoid_s01((h + offsets[variant % len(offsets)] + accent_rotation) % 360, ac)
    accent = _hex(_mid(a["l"]), ac, ah)
    neutral_hue = m.get("neutral_hue", h)
    return primary, accent, neutral_hue, notes


def _neutrals(scheme: str, hue: float, chroma: float) -> dict[TokenRole, str]:
    cfg = _cfg()
    s, n = cfg["scheme"][scheme], cfg["neutral"]
    c = max(chroma, n["chroma_min"])
    out = {}
    for role, key in _SCHEME_KEYS.items():
        rc = c * n["text_chroma_ratio"] if role in (R.TEXT, R.TEXT_MUTED) else c
        out[role] = _hex(s[key], rc, hue)
    return out


def _derive(colors: dict[TokenRole, str], l_range: list[float]) -> dict[str, str]:
    """on-primary·link (config derived_contrast)."""
    need = {fg: float(mn) for fg, _, mn in _cfg()["derived_contrast"]}
    p, bg = colors[R.PRIMARY], colors[R.BACKGROUND]
    candidates = sorted((colors[R.TEXT], bg), key=lambda c: -contrast(c, p))
    on = candidates[0]
    if contrast(on, p) < need["on-primary"]:  # 대비가 큰 쪽부터 밝기를 옮겨 본다
        moved = (_move_lightness(c, p, need["on-primary"], l_range) for c in candidates)
        on = next((c for c in moved if c is not None), on)
    link = p
    if contrast(p, bg) < need["link"]:
        link = _move_lightness(p, bg, need["link"], l_range) or colors[R.TEXT]
    return {"on-primary": on, "link": link}


def _correct(
    colors: dict[TokenRole, str], fixed: set[TokenRole], notes: list[str]
) -> tuple[dict[str, str], list[ContrastCheck]]:
    cfg = _cfg()
    pairs = []
    for fg, bg, mn, *fixed_mn in cfg["contrast"]:
        fg, bg = R(fg), R(bg)
        need = float(fixed_mn[0] if fixed_mn and fg in fixed else mn)
        if need > 0:
            pairs.append((fg, bg, need))
    l_range = cfg["neutral"]["l_range"]
    for _ in range(cfg["max_passes"]):
        changed = False
        for fg, bg, mn in pairs:
            if contrast(colors[fg], colors[bg]) >= mn:
                continue
            for mover, other in ((fg, bg), (bg, fg)):  # 글자 쪽 먼저, 고정이면 바탕 쪽
                if mover in fixed:
                    continue
                new = _move_lightness(colors[mover], colors[other], mn, l_range)
                if new is not None:
                    notes.append(f"{mover.value} {colors[mover]} → {new} ({other.value}와 대비 {mn}:1)")
                    colors[mover] = new
                    changed = True
                    break
        if not changed:
            break
    derived = _derive(colors, l_range)
    ui = cfg["fixed_primary_ui_contrast"]
    if R.PRIMARY in fixed and (r := contrast(colors[R.PRIMARY], colors[R.BACKGROUND])) < ui:
        notes.append(f"고정 주색과 배경 대비 {r:.2f}:1 < {ui}:1. 버튼에 테두리 필요")
    every = {**{r.value: c for r, c in colors.items()}, **derived}
    pairs += [(fg, bg, float(mn)) for fg, bg, mn in cfg["derived_contrast"]]
    checks = [
        ContrastCheck(str(fg), str(bg), round(contrast(every[fg], every[bg]), 2), mn) for fg, bg, mn in pairs
    ]
    return derived, checks


def build_palette(
    *,
    mood: Mood | str | None = None,
    main_color: str | None = None,
    brand_color: str | None = None,
    fixed: dict[TokenRole, str] | None = None,
    scheme: str | None = None,
    variant: int = 0,
    accent_rotation: float = 0.0,
) -> Palette:
    """역할 팔레트 하나.

    main_color: 사용자가 직접 넣은 메인 색. 주색으로 고정한다 (FR-08, 색 고정 시 규칙)
    brand_color: 원본 브랜드색 (잠그지 않은 것). 주색 시드로만 쓴다
    fixed: 잠근 색 등 바꾸면 안 되는 역할 → 색. 대비 보정은 반대쪽을 옮긴다
    scheme: light·dark. None이면 밝은 바탕으로 만들고, 대비를 못 맞추면 어두운 바탕으로 다시 만든다
    variant·accent_rotation: 3안용 강조색 위치 (variant_palettes가 쓴다)
    """
    if scheme is None:
        light = build_palette(
            mood=mood, main_color=main_color, brand_color=brand_color, fixed=fixed,
            scheme="light", variant=variant, accent_rotation=accent_rotation,
        )  # fmt: skip
        if light.passed:
            return light
        dark = build_palette(
            mood=mood, main_color=main_color, brand_color=brand_color, fixed=fixed,
            scheme="dark", variant=variant, accent_rotation=accent_rotation,
        )  # fmt: skip
        if dark.passed:
            dark.notes.insert(0, "밝은 바탕에서 대비를 맞출 수 없어 어두운 바탕으로 만듦")
            return dark
        return light
    if scheme not in SCHEMES:
        raise ValueError(f"scheme은 {SCHEMES} 중 하나: {scheme!r}")

    key, m = _mood_cfg(mood)
    pinned = {R(role): to_hex(v) for role, v in (fixed or {}).items() if to_hex(v)}
    if main_color:
        pinned[R.PRIMARY] = to_hex(main_color) or main_color
    seed = pinned.get(R.PRIMARY) or brand_color
    primary, accent, n_hue, notes = _seed_colors(key, m, seed, R.PRIMARY in pinned, variant, accent_rotation)

    colors = {R.PRIMARY: primary, R.ACCENT: accent, **_neutrals(scheme, n_hue, m["neutral_chroma"])}
    colors.update(pinned)
    derived, checks = _correct(colors, set(pinned), notes)
    return Palette(
        colors=colors, scheme=scheme, mood=key, fixed=set(pinned), derived=derived, checks=checks, notes=notes
    )


def variant_palettes(count: int = 3, **kwargs) -> list[Palette]:
    """3안 팔레트. 강조색이 서로 CIEDE2000 기준 이상 다를 때까지 강조 색상각을 돌린다 (11절).

    바탕 밝기(scheme)는 1안을 따라 맞춘다. 강조색을 잠갔으면 돌리지 않는다 (색 고정 시 규칙은 다양성 가드가 본다).
    """
    cfg = _cfg()
    min_de = load_yaml("guards.yaml")["diversity"]["accent_delta_e_min"]
    out: list[Palette] = []
    for i in range(count):
        rotation = 0.0
        for _ in range(cfg["variant_max_tries"]):
            p = build_palette(**kwargs, variant=i, accent_rotation=rotation)
            if R.ACCENT in p.fixed or all(
                delta_e(p.colors[R.ACCENT], q.colors[R.ACCENT]) >= min_de for q in out
            ):
                break
            rotation += cfg["variant_hue_step_deg"]
        out.append(p)
        kwargs = {**kwargs, "scheme": out[0].scheme}
    return out
