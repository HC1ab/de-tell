"""신호별 수정 규칙 적용 (PRD 8절 '신호별 수정 규칙' 표). 담당: #38

토큰 치환으로 해결되지 않는 신호를 규칙으로 처리해 패치에 덧붙인다. 규칙은 신호마다 rules/sNN_*.py에 있다.
- 수정 강도(7절, #54): 약은 규칙 없음(토큰도 색·글꼴만, rules/strength.py), 중(MVP 기본)은 신호별 규칙,
  강은 중 + 여백 미세 조정·카드 안 정렬 (신호와 짝이 없어 원인은 사용자 선택 'strength')
- 배치 신호(S09·S10)는 배치를 바꾸지 않고 정렬·대비·강조 처리로만 푼다
- 문구는 고치지 않는다. S17(그리고 S08 라벨 삭제, S14 통계 배너, S15 이모지)은 CssPatch.suggestions에 제안만 낸다
- 재진단 게이트(#37)가 남은 신호의 규칙만 다시 적용할 수 있게 `only`를 받는다. 다시 적용할 때마다 그 신호의
  회차가 하나 오르고, 규칙은 회차에 따라 범위를 넓힌다. 이미 바꾼 속성은 다시 쓰지 않는다

패치 형식은 tokens/patch.py와 같다: 선택자 우선순위를 올려 덮고(!important 없음), 인라인 style 값은
CssPatch.inline으로 남기고, 상속되는 속성을 바꾸면 잠근 하위 요소에는 원래 값을 다시 적는다.
신호마다 `/* detell:rule S01 round 1 */` 주석으로 묶어 몇 회차인지 패치만 보고 알 수 있게 한다.
"""

from __future__ import annotations

import re

from worker.collector.schema import StyleTree
from worker.contracts.diagnosis import Diagnosis, SignalScore
from worker.contracts.selection import Selection, Strength
from worker.contracts.tokens import Cause, CauseType, Change, CssPatch, InlineEdit
from worker.rules.base import Decl, RuleContext, RuleOutput, registry
from worker.rules.strength import STRONG_CAUSE, STRONG_MARK, strong_rules
from worker.signals.base import load_config as load_signal_config
from worker.tokens.bind import locked_ids
from worker.tokens.patch import boost
from worker.utils.config import load_yaml
from worker.utils.css import inline_decl

_IMPORT = re.compile(r"^@import [^\n]*;\n?", re.MULTILINE)
# 부모에서 자식으로 물려받는 속성. 바꾸면 잠근 하위 요소에 원래 값을 다시 적는다
_INHERITED = frozenset(
    {
        "color",
        "font-family",
        "font-style",
        "text-align",
        "text-transform",
        "letter-spacing",
        "-webkit-text-fill-color",
    }
)


def marker(signal_id: str, round_: int) -> str:
    return f"/* detell:rule {signal_id} round {round_} */"


def applied_rounds(css: str, signal_id: str) -> int:
    """이 신호 규칙이 패치에 몇 번 들어갔는가."""
    return len(re.findall(rf"/\* detell:rule {re.escape(signal_id)} round \d+ \*/", css))


def fix_signal(
    signal_id: str,
    tree: StyleTree,
    signal: SignalScore,
    patch: CssPatch,
    selection: Selection,
    round_: int = 1,
) -> RuleOutput:
    """신호 하나의 규칙만 돌린다 (재진단 게이트·테스트용). 규칙이 없으면 빈 결과."""
    fn = registry().get(signal_id)
    if fn is None:
        return RuleOutput()
    cfg = load_yaml("rules.yaml")
    spec = load_signal_config()["signals"].get(signal_id, {})
    ctx = RuleContext(
        tree=tree,
        signal=signal,
        selection=selection,
        patch=patch,
        params=cfg.get(signal_id) or {},
        common=cfg["common"],
        signal_params=spec.get("params") or {},
        round=round_,
    )
    return fn(ctx)


def _rule_line(selectors: list[str], decls: list[tuple[str, str]]) -> str:
    body = " ".join(f"{p}: {v};" for p, v in decls)
    return f"{', '.join(selectors)} {{ {body} }}"


def _render(decls: list[Decl]) -> list[str]:
    """같은 대상의 선언을 한 규칙으로 묶는다. 순서는 처음 나온 순서."""
    groups: dict[tuple[str, str | None, bool], list[tuple[str, str]]] = {}
    for d in decls:
        groups.setdefault((d.selector, d.pseudo, d.state), []).append((d.property, d.value))
    lines = []
    for (sel, pseudo, state), body in groups.items():
        base = boost(sel)
        if state:
            targets = [f"{base}:hover", f"{base}:focus-visible"]
        else:
            targets = [f"{base}::{pseudo}" if pseudo else base]
        lines.append(_rule_line(targets, body))
    return lines


class _Builder:
    """패치에 규칙 출력을 하나씩 합친다. 같은 속성은 다시 쓰지 않고, 인라인 값·잠근 하위 요소를 함께 챙긴다."""

    def __init__(self, tree: StyleTree, patch: CssPatch, selection: Selection):
        self.tree, self.patch = tree, patch
        self.imports = [line.rstrip("\n") for line in _IMPORT.findall(patch.css)]
        self.body = _IMPORT.sub("", patch.css)
        self.changes = list(patch.changes)
        self.inline = list(patch.inline)
        self.suggestions = list(patch.suggestions)
        self._seen = {(s.signal, s.kind, s.selector, s.match) for s in self.suggestions}
        self.locked = locked_ids(tree, selection.locks.selectors) if selection.locks.selectors else set()
        self.blocks: list[str] = []

    def current(self) -> CssPatch:
        return CssPatch(
            css=self.patch.css, changes=self.changes, inline=self.inline, suggestions=self.suggestions
        )

    def add(self, out: RuleOutput, cause: Cause, mark: str) -> None:
        kept: list[Decl] = []
        for d in out.decls:
            key = (d.target, d.property)
            if not d.state:
                existing = [c for c in self.changes if (c.selector, c.property) == key]
                if existing:
                    if not d.override or any(c.after == d.value for c in existing):
                        continue
                    self.changes = [c for c in self.changes if (c.selector, c.property) != key]
                    self.inline = [e for e in self.inline if (e.selector, e.property) != key]
                self.changes.append(
                    Change(
                        cause=cause, selector=d.target, property=d.property, before=d.before, after=d.value
                    )
                )
                node = self.tree.by_selector(d.selector)
                if (
                    d.pseudo is None
                    and node is not None
                    and (dec := inline_decl(node, d.property)) is not None
                ):
                    self.inline.append(
                        InlineEdit(
                            selector=d.selector, property=d.property, value=d.value, important=dec.important
                        )
                    )
            kept.append(d)
        kept += _pin_locked(self.tree, kept, self.locked)
        for s in out.suggestions:
            k = (s.signal, s.kind, s.selector, s.match)
            if k not in self._seen:
                self._seen.add(k)
                self.suggestions.append(s)
        for line in out.imports:
            if line not in self.imports:
                self.imports.append(line)
        if kept:
            self.blocks.append("\n".join([mark, *_render(kept)]))

    def build(self) -> CssPatch:
        if not self.blocks and len(self.suggestions) == len(self.patch.suggestions):
            return self.patch
        css = "".join(line + "\n" for line in self.imports) + self.body
        if self.blocks:
            css = css.rstrip("\n") + ("\n" if css.strip() else "") + "\n".join(self.blocks) + "\n"
        return CssPatch(css=css, changes=self.changes, inline=self.inline, suggestions=self.suggestions)


def apply_rules(
    tree: StyleTree,
    diagnosis: Diagnosis,
    patch: CssPatch,
    selection: Selection,
    only: set[str] | None = None,
) -> CssPatch:
    """patch에 규칙을 더한 새 패치. only가 있으면 그 신호 ID들의 규칙만.

    수정 강도(#54, 7절): 약이면 규칙을 쓰지 않는다(토큰만). 강이면 첫 적용 때 여백 미세 조정·카드 안 정렬을 더한다.
    """
    if selection.strength == Strength.LIGHT:
        return patch
    b = _Builder(tree, patch, selection)
    for signal in sorted(diagnosis.signals, key=lambda s: s.id):
        if only is not None and signal.id not in only:
            continue
        if signal.strength <= 0:
            continue
        round_ = applied_rounds(patch.css, signal.id) + 1
        out = fix_signal(signal.id, tree, signal, b.current(), selection, round_)
        b.add(out, Cause(type=CauseType.SIGNAL, id=signal.id), marker(signal.id, round_))
    if selection.strength == Strength.STRONG and only is None and STRONG_MARK not in patch.css:
        b.add(strong_rules(tree, selection), Cause(type=CauseType.USER_CHOICE, id=STRONG_CAUSE), STRONG_MARK)
    return b.build()


def _pin_locked(tree: StyleTree, decls: list[Decl], locked: set[int]) -> list[Decl]:
    """상속되는 속성을 바꾼 요소 아래의 잠근 요소에 원래 계산값을 다시 적는다 (tokens/patch.py와 같은 원칙)."""
    if not locked:
        return []
    out: list[Decl] = []
    done: set[tuple[str, str]] = set()
    for d in decls:
        if d.pseudo or d.state or d.property not in _INHERITED:
            continue
        root = tree.by_selector(d.selector)
        if root is None:
            continue
        stack = list(tree.children(root.id))
        while stack:
            n = stack.pop()
            stack += tree.children(n.id)
            if n.id in locked and (n.selector, d.property) not in done and (v := n.styles.get(d.property)):
                done.add((n.selector, d.property))
                out.append(Decl(n.selector, d.property, v, before=v))
    return out
