"""비전 LLM 비평 (#55): 번호 상자, 응답 검사, few-shot, planner·파이프라인 연결."""

from __future__ import annotations

import io
import json

import pytest
from PIL import Image
from test_pipeline import SNAP, FakeRenderer, stages  # noqa: F401 - fixture
from test_planner import ALL3, DIAG, ORIGINAL, SEL, FakeClient, _reply, _variant

from worker import pipeline
from worker.contracts.guards import GuardKind, GuardResult
from worker.contracts.selection import Selection
from worker.llm import LlmError
from worker.planner import critique as C
from worker.planner.plan import plan_tokens

TREE = SNAP.captures["desktop"].tree


def _png(w: int, h: int) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, format="PNG")
    return buf.getvalue()


class VisionClient:
    model_version = "fake/vision"

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete(self, prompt, *, images=(), system=None, temperature=1.0):
        self.calls.append({"prompt": json.loads(prompt), "images": list(images), "system": system})
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def _items(*items) -> str:
    return json.dumps({"items": list(items)}, ensure_ascii=False)


PAGE = (
    """<!doctype html><html lang="ko"><body style="margin:0">
<section style="padding:40px"><h1>제목</h1><a href="#" style="background:#6d28d9;color:#fff;padding:8px">시작하기</a></section>
<section style="display:flex">"""
    + "".join(
        f'<div style="width:200px;height:120px;margin:8px;padding:12px;border-radius:16px;box-shadow:0 4px 12px #0002">'
        f"<h3>카드 {i}</h3><p>설명</p></div>"
        for i in range(4)
    )
    + "</section></body></html>"
)


def test_marks_are_drawn_on_cropped_jpeg(_browser):
    pytest.importorskip("playwright")
    from worker.collector.render import Renderer
    from worker.collector.schema import DESKTOP

    with Renderer(allow_private=True, browser=_browser) as r:
        cap = r.render_html(PAGE, None, DESKTOP)
    marked = C.mark_screenshot(cap.screenshot, cap.tree)
    im = Image.open(io.BytesIO(marked.image))
    assert im.format == "JPEG" and im.width <= C._cfg()["image_width_px"]
    assert len(marked.marks) == len(marked.legend) <= C._cfg()["max_marks"]
    assert set(marked.marks) == set(range(1, len(marked.marks) + 1))
    kinds = {line.split(" ")[1] for line in marked.legend}
    assert {"제목", "버튼", "카드"} <= kinds
    assert all(cap.tree.by_selector(sel) is not None for sel in marked.marks.values())


def test_parse_keeps_only_style_axes_known_marks_and_remaining_signals():
    marks = {1: "h1", 2: "a.btn"}
    reply = "설명\n" + _items(
        {"mark": 1, "axis": "color", "signal": "S01", "issue": "보라", "suggestion": "초록"},
        {"mark": 2, "axis": "layout", "signal": None, "issue": "배치", "suggestion": "옮김"},  # 못 바꾸는 축
        {"mark": 9, "axis": "radius", "signal": None, "issue": "없는 번호", "suggestion": "-"},
        {
            "mark": None,
            "axis": "shadow",
            "signal": "S12",
            "issue": "그림자",
            "suggestion": "빼기",
        },  # 안 남은 신호
        {"mark": 2, "axis": "font"},  # 형식 틀림
    )
    got = C._parse(reply, marks, {"S01"}, limit=5)
    assert [(i.mark, i.axis, i.signal) for i in got] == [(1, "color", "S01"), (None, "shadow", None)]
    assert len(C._parse(reply, marks, {"S01"}, limit=1)) == 1
    with pytest.raises(ValueError):
        C._parse("모르겠습니다", marks, set(), limit=5)


def test_critique_sends_examples_then_target(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "examples_dir", lambda: tmp_path)
    (tmp_path / "de15.jpg").write_bytes(b"jpg")  # de18은 이미지 없음 → 설명만
    client = VisionClient(
        LlmError("503"),
        _items({"mark": None, "axis": "color", "signal": "S01", "issue": "보라", "suggestion": "초록으로"}),
    )
    got = C.critique_variant(_png(TREE.page.viewport.width, 3000), TREE, ["S01"], client)
    assert got is not None
    crit, marks = got
    assert crit.prompt_version == C._cfg()["prompt"] and crit.model_version == "fake/vision"
    call = client.calls[-1]
    assert len(call["images"]) == 2 and call["images"][0] == b"jpg"
    ex = {e["site"]: e for e in call["prompt"]["examples"]}
    assert ex["리메인커리어"]["image"] == 1 and "image" not in ex["온플루"]
    assert call["prompt"]["target"]["image"] == 2 and call["prompt"]["target"]["remaining_signals"] == ["S01"]
    assert crit.for_planner(marks)[0]["where"] == "페이지 전체" and crit.items[0].signal == "S01"


def test_critique_gives_up_quietly():
    client = VisionClient("엉뚱한 답", "또 엉뚱한 답")
    assert C.critique_variant(_png(TREE.page.viewport.width, 800), TREE, [], client) is None


def test_planner_gets_critique_only_for_redrawn_variants():
    previous = plan_tokens(DIAG, SEL, ORIGINAL, client=FakeClient(ALL3))
    client = FakeClient(_reply(_variant("bold", tokens={"radius.card": "16px"})))
    note = {"where": "h1", "axis": "color", "signal": "S01", "issue": "보라", "suggestion": "초록"}
    plan_tokens(
        DIAG,
        SEL,
        ORIGINAL,
        previous=previous,
        retry_variants=[2],
        critiques={0: [note], 2: [note]},
        client=client,
    )
    task = client.calls[0]["prompt"]["task"]
    assert task["critique"] == {"bold": [note]} and "참고" in task["critique_note"]
    plan_tokens(DIAG, SEL, ORIGINAL, client=(c := FakeClient(ALL3)))
    assert "critique" not in c.calls[0]["prompt"]["task"]


def _redraw_once(monkeypatch):
    verdicts = iter([False, True])
    monkeypatch.setattr(
        pipeline,
        "check_diversity",
        lambda vectors, color_fixed, **kw: GuardResult(
            kind=GuardKind.DIVERSITY, passed=next(verdicts), retry_axes=["font_class"]
        ),
    )
    seen = []
    real = pipeline.plan_tokens
    monkeypatch.setattr(
        pipeline, "plan_tokens", lambda *a, **kw: (seen.append(kw.get("critiques")), real(*a, **kw))[1]
    )
    return seen


def test_pipeline_critiques_before_redraw_when_enabled(stages, monkeypatch):  # noqa: F811
    seen = _redraw_once(monkeypatch)
    monkeypatch.setattr(C, "enabled", lambda: True)
    monkeypatch.setattr(pipeline, "get_client", lambda: object())
    crit = C.Critique(
        items=[C.CritiqueItem(mark=1, axis="color", issue="보라", suggestion="초록")],
        prompt_version="critique.v1",
        model_version="fake",
    )
    monkeypatch.setattr(C, "critique_variant", lambda png, tree, remaining, client: (crit, {1: "h1"}))
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    assert seen[0] is None and set(seen[1]) == {0, 1, 2} and seen[1][0][0]["where"] == "h1"
    assert all(v.critique is crit for v in r.variants)
    # 비평은 통과 여부에 쓰지 않는다
    assert all(v.guard(GuardKind.DIVERSITY).passed for v in r.variants)


def test_pipeline_skips_critique_when_disabled(stages, monkeypatch):  # noqa: F811
    seen = _redraw_once(monkeypatch)
    monkeypatch.setattr(C, "critique_variant", lambda *a: pytest.fail("비평을 부르면 안 됨"))
    r = pipeline.restyle(SNAP, Selection(), renderer=FakeRenderer())
    assert seen == [None, None] and all(v.critique is None for v in r.variants)
