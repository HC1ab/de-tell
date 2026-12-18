"""비전 비평(#55) few-shot 이미지 만들기: 디자이너 사이트 첫 화면 → data/critique_examples/<id>.jpg

    python eval/capture_critique_examples.py

- 목록: config/pipeline.yaml critique.examples (id는 datasets/korean_sites.csv)
- 스크린샷은 저장소에 넣지 않는다 (.gitignore의 /data/). 워커가 쓰려면 같은 폴더에 두거나 이 스크립트를 한 번 돌린다
- 비평 대상 화면과 같은 높이(crop_height_px)·너비(image_width_px)로 자른다
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    from worker.collector.schema import DESKTOP
    from worker.collector.snapshot import capture_url
    from worker.planner.critique import _cfg, _jpeg, examples_dir

    cfg = _cfg()
    sites = {
        r["id"]: r["url"]
        for r in csv.DictReader(open(ROOT / "datasets" / "korean_sites.csv", encoding="utf-8"))
    }
    out = examples_dir()
    out.mkdir(parents=True, exist_ok=True)
    for ex in cfg["examples"]:
        cap = capture_url(sites[ex["id"]], viewports=(DESKTOP,)).captures["desktop"]
        im = Image.open(io.BytesIO(cap.screenshot)).convert("RGB")
        scale = im.width / cap.tree.page.viewport.width
        im = im.crop((0, 0, im.width, min(im.height, int(cfg["crop_height_px"] * scale))))
        path = out / f"{ex['id']}.jpg"
        path.write_bytes(_jpeg(im, cfg["image_width_px"]))
        print(ex["id"], path.relative_to(ROOT), f"{path.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
