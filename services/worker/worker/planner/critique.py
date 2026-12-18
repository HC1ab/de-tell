"""비전 LLM 비평 (PRD 8절 6단계, 9절). 담당: #55

다시 뽑을 안의 수정 후 화면에 번호 상자를 그려 보내고(UICrit 방식), 디자이너 사이트 예시(few-shot)와 비교해
'어디가 아직 AI가 만든 티가 나는지'를 묻는다. 비평은 다음 토큰 계획의 참고 입력으로만 쓰고,
통과 여부는 언제나 규칙·검사기가 정한다 (보존·재진단·다양성 가드는 비평을 보지 않는다).

- 설정: config/pipeline.yaml critique (기본 꺼짐. 켜면 다시 뽑을 안마다 비전 호출 1번)
- 프롬프트: prompts/<critique.prompt>.md. 결과에 prompt_version·model_version을 남긴다
- few-shot 이미지: data/critique_examples/<id>.jpg (eval/capture_critique_examples.py로 찍는다. 저장소에 넣지 않음)
  이미지가 없으면 그 예시는 설명만 보낸다
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw
from pydantic import BaseModel, ValidationError

from common.settings import get_settings
from worker.collector.schema import StyleNode, StyleTree
from worker.llm import LlmClient, LlmError
from worker.planner.plan import load_prompt
from worker.signals.base import CheckContext
from worker.utils.config import load_yaml

AXES = ("color", "font", "radius", "shadow", "border", "icon", "motion")
_BOX = (220, 38, 38)


def _cfg() -> dict:
    return load_yaml("pipeline.yaml")["critique"]


def enabled() -> bool:
    return bool(_cfg().get("enabled"))


class CritiqueItem(BaseModel):
    mark: int | None = None  # 화면 번호. 페이지 전체 이야기면 null
    axis: str
    signal: str | None = None
    issue: str
    suggestion: str


class Critique(BaseModel):
    items: list[CritiqueItem]
    prompt_version: str
    model_version: str

    def for_planner(self, marks: dict[int, str]) -> list[dict]:
        """토큰 계획에 넣을 모양. 번호 대신 선택자를 준다 (planner는 화면을 못 본다)."""
        return [
            {
                "where": marks.get(i.mark, "페이지 전체") if i.mark is not None else "페이지 전체",
                "axis": i.axis,
                "signal": i.signal,
                "issue": i.issue,
                "suggestion": i.suggestion,
            }
            for i in self.items
        ]


@dataclass
class Marked:
    image: bytes  # 번호 상자를 그린 JPEG
    marks: dict[int, str]  # 번호 → 선택자
    legend: list[str]  # "3: 버튼 '시작하기'" 같은 줄


# ───────────── 번호 붙이기 ─────────────


def _kind(n: StyleNode, cards: set[int]) -> str | None:
    if n.tag in ("h1", "h2", "h3"):
        return "제목"
    if n.id in cards:
        return "카드"
    bg = n.styles.get("background-color", "")
    if n.tag in ("a", "button") and bg not in ("", "transparent", "rgba(0, 0, 0, 0)") and n.text.strip():
        return "버튼"
    if n.tag in ("section", "header", "footer"):
        return "구역"
    return None


def pick_marks(tree: StyleTree, height: float, limit: int) -> list[tuple[StyleNode, str]]:
    """잘라 보낼 높이 안에서 비평할 만한 요소를 고른다. 종류마다 고르게, 위에서부터."""
    ctx = CheckContext(tree=tree)
    cards = {c.id for c in ctx.cards()}
    groups: dict[str, list[StyleNode]] = {}
    for n in ctx.nodes():
        if n.bbox.y >= height or n.bbox.w < 24 or n.bbox.h < 12:
            continue
        if (k := _kind(n, cards)) is not None:
            groups.setdefault(k, []).append(n)
    picked: list[tuple[StyleNode, str]] = []
    order = ["제목", "버튼", "카드", "구역"]
    while len(picked) < limit and any(groups.get(k) for k in order):
        for k in order:
            if groups.get(k) and len(picked) < limit:
                picked.append((groups[k].pop(0), k))
    return sorted(picked, key=lambda p: (p[0].bbox.y, p[0].bbox.x))


def mark_screenshot(png: bytes, tree: StyleTree) -> Marked:
    cfg = _cfg()
    im = Image.open(io.BytesIO(png)).convert("RGB")
    scale = im.width / tree.page.viewport.width  # 스크린샷 픽셀 / CSS 픽셀
    height = min(im.height / scale, cfg["crop_height_px"])
    im = im.crop((0, 0, im.width, int(height * scale)))
    picked = pick_marks(tree, height, cfg["max_marks"])

    draw = ImageDraw.Draw(im)
    marks, legend = {}, []
    for no, (n, kind) in enumerate(picked, start=1):
        b = n.bbox
        box = [b.x * scale, b.y * scale, (b.x + b.w) * scale, (b.y + b.h) * scale]
        draw.rectangle(box, outline=_BOX, width=max(2, int(3 * scale)))
        label = str(no)
        tx, ty = box[0], max(0, box[1] - 22 * scale)
        draw.rectangle([tx, ty, tx + (14 + 10 * len(label)) * scale, ty + 22 * scale], fill=_BOX)
        draw.text((tx + 5 * scale, ty + 3 * scale), label, fill=(255, 255, 255), font_size=int(16 * scale))
        marks[no] = n.selector
        text = n.text.strip().replace("\n", " ")[:20]
        legend.append(f"{no}: {kind}" + (f" '{text}'" if text else ""))
    return Marked(image=_jpeg(im, cfg["image_width_px"]), marks=marks, legend=legend)


def _jpeg(im: Image.Image, width: int) -> bytes:
    if im.width > width:
        im = im.resize((width, int(im.height * width / im.width)))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=75)
    return buf.getvalue()


# ───────────── few-shot ─────────────


def examples_dir() -> Path:
    return Path(get_settings().config_dir).parent / "data" / "critique_examples"


def _examples() -> tuple[list[dict], list[bytes]]:
    """(설명 목록, 이미지 목록). 설명의 image 번호는 보내는 이미지 순서 (1부터, 비평 대상은 마지막)."""
    notes, images = [], []
    for ex in _cfg().get("examples") or []:
        path = examples_dir() / f"{ex['id']}.jpg"
        item = {"site": ex["name"], "category": ex["category"], "why_not_ai": ex["note"]}
        if path.exists():
            images.append(path.read_bytes())
            item["image"] = len(images)
        notes.append(item)
    return notes, images


# ───────────── 호출 ─────────────


def _parse(reply: str, marks: dict[int, str], signals: set[str], limit: int) -> list[CritiqueItem]:
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("JSON 객체가 없음")
    data = json.loads(reply[start : end + 1])
    raw = data.get("items") if isinstance(data, dict) else None
    if not isinstance(raw, list):
        raise ValueError("items 목록이 없음")
    out = []
    for r in raw:
        try:
            item = CritiqueItem.model_validate(r)
        except ValidationError:
            continue
        if item.axis not in AXES or (item.mark is not None and item.mark not in marks):
            continue  # 토큰으로 못 바꾸는 축(배치·문구)이나 없는 번호는 버린다
        if item.signal not in signals:  # 검사기가 아직 남았다고 본 신호만 (모델이 아무 ID나 붙이는 일이 잦다)
            item.signal = None
        out.append(item)
    return out[:limit]


def critique_variant(
    png: bytes, tree: StyleTree, remaining: list[str], client: LlmClient
) -> tuple[Critique, dict[int, str]] | None:
    """수정 후 화면 한 장을 비평한다. remaining: 아직 남은 신호 ID. 실패하면 None (비평 없이 진행)."""
    cfg = _cfg()
    version = cfg["prompt"]
    marked = mark_screenshot(png, tree)
    notes, images = _examples()
    message = json.dumps(
        {
            "examples": notes,
            "target": {"image": len(images) + 1, "marks": marked.legend, "remaining_signals": remaining},
            "axes": list(AXES),
            "max_items": cfg["max_items"],
        },
        ensure_ascii=False,
    )
    signals = set(remaining) & set(load_yaml("signals.yaml")["signals"])
    for _ in range(1 + cfg["max_retries"]):
        try:
            reply = client.complete(
                message,
                images=[*images, marked.image],
                system=load_prompt(version),
                temperature=cfg["temperature"],
            )
            items = _parse(reply, marked.marks, signals, cfg["max_items"])
        except (LlmError, ValueError):
            continue
        return Critique(items=items, prompt_version=version, model_version=client.model_version), marked.marks
    return None
