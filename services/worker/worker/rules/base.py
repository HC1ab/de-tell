"""수정 규칙 공통 틀 (PRD 8절 '신호별 수정 규칙'). 담당: #38

규칙 하나 = 파일 하나 (sNN_이름.py, 신호 검사기와 같은 번호). 아래처럼 함수 하나를 등록하면 apply_rules()가 부른다.

    @rule("S01")
    def fix(ctx: RuleContext) -> RuleOutput:
        return RuleOutput(decls=[Decl(n.selector, "background-color", ctx.primary(), before=...)])

- 입력: RuleContext (데스크톱 트리, 그 신호의 진단 결과, 사용자 선택, 지금까지의 패치, config/rules.yaml 값, 회차)
- 출력: RuleOutput (덮어쓸 선언, 제안, @import 줄). CSS 문자열·Change·인라인 값은 apply.py가 한곳에서 만든다
- 잠근 요소는 ctx.node()·ctx.nodes()에서 이미 빠져 있다
- 회차(round): 1회차는 진단 근거 요소만 좁게, 재진단 게이트가 다시 넘기면 2회차부터 범위를 넓힌다
"""

from __future__ import annotations

import importlib
import pkgutil
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import cached_property

from coloraide import Color

from worker.collector.schema import StyleNode, StyleTree
from worker.contracts.diagnosis import SignalScore
from worker.contracts.selection import Selection
from worker.contracts.tokens import CssPatch, Suggestion, TokenRole
from worker.signals.base import CheckContext
from worker.signals.base import load_config as load_signal_config
from worker.utils.color import delta_e, hue_in, is_chromatic, parse, to_hex
from worker.utils.css import page_background

COLOR_PROPS = frozenset(
    {"color", "background-color", "fill", "stroke"}
    | {f"border-{side}-color" for side in ("top", "right", "bottom", "left")}
)


@dataclass(frozen=True)
class Decl:
    """요소 하나에 덮어쓸 선언 하나."""

    selector: str
    property: str
    value: str
    before: str = ""  # 원본 계산값 (변경 내역용)
    pseudo: str | None = None  # 'before'·'after'면 그 가상 요소에
    state: bool = False  # True면 :hover·:focus-visible에도 (버튼 배경색을 바꿀 때 반응 색)
    override: bool = False  # 토큰 패치가 이미 바꾼 속성도 덮는다 (규칙이 토큰 값을 이겨야 하는 경우)

    @property
    def target(self) -> str:
        return f"{self.selector}::{self.pseudo}" if self.pseudo else self.selector


@dataclass
class RuleOutput:
    decls: list[Decl] = field(default_factory=list)
    suggestions: list[Suggestion] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)  # 웹 글꼴 @import (패치 맨 앞으로 옮긴다)
    note: str = ""


FixFn = Callable[["RuleContext"], RuleOutput]
_REGISTRY: dict[str, FixFn] = {}


def rule(signal_id: str) -> Callable[[FixFn], FixFn]:
    def deco(fn: FixFn) -> FixFn:
        if signal_id in _REGISTRY:
            raise ValueError(f"{signal_id} 규칙이 두 번 등록됨")
        _REGISTRY[signal_id] = fn
        return fn

    return deco


def registry() -> dict[str, FixFn]:
    """sNN_*.py 모듈을 모두 불러와 등록된 규칙을 돌려준다."""
    pkg = importlib.import_module("worker.rules")
    for mod in pkgutil.iter_modules(pkg.__path__):
        if mod.name[:1] == "s" and mod.name[1:3].isdigit():
            importlib.import_module(f"worker.rules.{mod.name}")
    return dict(_REGISTRY)


def mix(a: str, b: str, t: float) -> str:
    """a에 b를 t만큼 섞은 불투명 #rrggbb (OKLab)."""
    return (
        Color(a)
        .mix(Color(b), t, space="oklab")
        .convert("srgb")
        .fit(method="oklch-chroma")
        .to_string(hex=True)
    )


def with_alpha(color: str, alpha: float) -> str:
    """색의 불투명도만 바꾼다. 1이면 #rrggbb."""
    hx = to_hex(color) or color
    if alpha >= 1:
        return hx
    c = Color(hx).convert("srgb")
    r, g, b = (round(max(0.0, min(1.0, v)) * 255) for v in c.coords())
    return f"rgba({r}, {g}, {b}, {round(alpha, 3)})"


def alpha_of(color: str) -> float:
    c = parse(color) if color else None
    return c.alpha() if c is not None else 1.0


@dataclass
class RuleContext:
    tree: StyleTree  # 데스크톱(1440px)
    signal: SignalScore  # 수정 전 진단의 이 신호
    selection: Selection
    patch: CssPatch  # 지금까지의 패치 (토큰 치환 + 앞 신호 규칙)
    params: dict  # rules.yaml의 이 신호 값
    common: dict  # rules.yaml common
    signal_params: dict  # signals.yaml의 이 신호 params (판정 기준을 같이 쓸 때)
    round: int = 1

    @cached_property
    def check(self) -> CheckContext:
        """신호 검사기와 같은 탐색 도우미 (잠근 요소 제외)."""
        return CheckContext(
            tree=self.tree, params=self.signal_params, locked=list(self.selection.locks.selectors)
        )

    def nodes(self, *, visible_only: bool = True) -> Iterator[StyleNode]:
        return self.check.nodes(visible_only=visible_only)

    def node(self, selector: str) -> StyleNode | None:
        """잠기지 않은 요소. 없거나 잠겼으면 None."""
        n = self.tree.by_selector(selector)
        return None if n is None or self.check.is_locked(n) else n

    def evidence(self) -> list[StyleNode]:
        """진단이 근거로 든 요소 (잠근 것 제외)."""
        return [n for s in self.signal.selectors if (n := self.node(s)) is not None]

    def backdrop(self, node: StyleNode) -> str:
        return page_background(self.tree, node)

    # ── 색 ──

    @cached_property
    def _color_map(self) -> list[tuple[str, str]]:
        """패치가 이미 바꾼 색: (원래 #hex, 새 값)."""
        out = []
        for c in self.patch.changes:
            if c.property in COLOR_PROPS and (b := to_hex(c.before)) and parse(c.after) is not None:
                out.append((b, c.after))
        return out

    def mapped(self, color: str) -> str | None:
        """이 색을 패치가 다른 색으로 바꿨으면 그 새 값 (가장 많이 쓴 것)."""
        hx = to_hex(color) if color else None
        if hx is None:
            return None
        limit = self.common["match_delta_e"]
        hits = Counter(after for before, after in self._color_map if delta_e(before, hx) <= limit)
        return hits.most_common(1)[0][0] if hits else None

    def is_purple(self, color: str) -> bool:
        p = load_signal_config()["signals"]["S01"]["params"]
        return is_chromatic(color, p["chroma_min"]) and hue_in(color, p["hue_min"], p["hue_max"])

    def is_locked_color(self, color: str) -> bool:
        hx = to_hex(color) if color else None
        limit = self.common["locked_delta_e"]
        return hx is not None and any(delta_e(hx, c) <= limit for c in self.selection.locks.colors)

    @cached_property
    def _primary(self) -> str:
        if self.selection.main_color:
            return to_hex(self.selection.main_color) or self.selection.main_color
        counts = Counter(
            to_hex(after)
            for _, after in self._color_map
            if is_chromatic(after, 0.05) and not self.is_purple(after)
        )
        counts.pop(None, None)
        if counts:
            return counts.most_common(1)[0][0]
        from worker.tokens.palette import build_palette  # 순환 import 방지

        fixed = {}
        for c in self.selection.locks.colors:
            if not self.is_purple(c) and is_chromatic(c, 0.05):
                fixed[TokenRole.PRIMARY] = c
                break
        return build_palette(mood=self.selection.mood, fixed=fixed).colors[TokenRole.PRIMARY]

    def primary(self) -> str:
        """새 주색: 메인 색 입력 > 패치가 쓴 유채색 중 가장 많은 것 > 선택 색감으로 만든 팔레트의 주색."""
        return self._primary

    def recolor(self, color: str) -> str:
        """원래 색 → 새 색. 패치가 바꾼 색이면 그 값, 보라면 새 주색, 아니면 그대로. 투명도는 유지."""
        new = self.mapped(color)
        if new is None or self.is_purple(new):
            new = self.primary() if self.is_purple(color) else color
        return with_alpha(new, alpha_of(color))

    def changed(self, selector: str, prop: str) -> bool:
        """패치가 이미 이 요소의 이 속성을 바꿨는가."""
        return any(c.selector == selector and c.property == prop for c in self.patch.changes)
