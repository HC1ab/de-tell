"""AI 기본값 근접도 임베딩 파일럿 (#24, FR-27, PRD 6.2절).

DINOv3로 첫 화면 스크린샷을 임베딩하고, 최근접 5개 중 AI 사이트 비율(근접도)을 본다.
그리고 스타일만 바꾸는 패치를 입혔을 때 이 값이 움직이는지 확인한다 (배치를 유지하는 서비스라 둔감할 수 있음).

    pip install -e ".[embed]"
    python eval/embed_pilot.py capture            # 데이터셋 사이트 스냅샷 → data/eval/snapshots/<id>/ (사이트당 10~20초)
    python eval/embed_pilot.py knn                # 근접도와 AI·디자이너 구분력
    python eval/embed_pilot.py patch [ID ...]     # 스타일 패치 전후 근접도 변화 (기본: 근접도 높은 AI 사이트 5개)

- 모델: timm `vit_small_patch16_dinov3.lvd1689m` (DINOv3 ViT-S/16, Meta DINOv3 License). 공식 facebook/ 저장소는
  약관 동의가 필요해 timm 미러를 쓴다
- 입력: 데스크톱 1440×900 첫 화면을 256×416(세로×가로)으로 줄여 넣는다. 화면 비율을 지키려고 정사각형으로 자르지 않는다
- 테스트 사이트 20개(#5)는 넣지 않는다 (PRD 14.9절)
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import statistics
import sys
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITES = ROOT / "datasets" / "korean_sites.csv"
OUT = ROOT / "data" / "eval"
SNAPS = OUT / "snapshots"
MODEL = "vit_small_patch16_dinov3.lvd1689m"
INPUT_HW = (256, 416)  # 1440×900 비율에 가깝고 16의 배수
FIRST_SCREEN = (1440, 900)
K = 5

# 파일럿용 '스타일만' 패치. 배치·문구·이미지는 그대로 두고 색·글꼴·모양만 바꾼다 (실제 3안의 대략적인 대역)
PILOT_CSS = """
:root{--primary:152 28% 22%!important;--primary-foreground:0 0% 100%!important;--background:40 14% 97%!important;
--foreground:150 10% 12%!important;--accent:28 55% 88%!important;--ring:152 28% 22%!important;--radius:0.125rem!important}
html,body{background-color:#f6f5f1!important}
body,body *{font-family:"Noto Serif KR","Nanum Myeongjo",Georgia,serif!important;text-shadow:none!important}
body *{border-radius:2px!important;box-shadow:none!important;backdrop-filter:none!important}
[class*="bg-gradient"],[class*="gradient"]{background-image:none!important}
[class*="bg-gradient"][class*="rounded"]{background-color:hsl(var(--primary))!important}
[class*="bg-clip-text"],[class*="text-transparent"]{color:#1f2a24!important;-webkit-text-fill-color:#1f2a24!important;background:none!important}
h1,h2,h3{letter-spacing:-0.01em!important}
"""


def _sites() -> list[dict]:
    with open(SITES, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))  # 예비 사이트도 참조 집합으로 쓴다 (집단 라벨만 필요)


# ── 임베딩 ──


@cache
def _model():
    import timm
    import torch

    m = timm.create_model(MODEL, pretrained=True, num_classes=0, dynamic_img_size=True).eval()
    torch.set_grad_enabled(False)
    return m


def _first_screen(png: bytes):
    from PIL import Image

    img = Image.open(io.BytesIO(png)).convert("RGB")
    return img.crop((0, 0, min(img.width, FIRST_SCREEN[0]), min(img.height, FIRST_SCREEN[1])))


def embed(images) -> list[list[float]]:
    """PIL 이미지 목록 → L2 정규화한 임베딩."""
    import torch
    import torch.nn.functional as F
    from torchvision.transforms.functional import normalize, resize, to_tensor

    m = _model()
    x = torch.stack(
        [
            normalize(to_tensor(resize(im, list(INPUT_HW))), [0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
            for im in images
        ]
    )
    return F.normalize(m(x), dim=-1).tolist()


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def ai_ratio(q: list[float], refs: list[tuple[str, bool, list[float]]], exclude: str, k: int = K) -> float:
    """refs = [(site_id, is_ai, emb)]. exclude(자기 자신)를 뺀 최근접 k개 중 AI 비율."""
    near = sorted((r for r in refs if r[0] != exclude), key=lambda r: -cosine(q, r[2]))[:k]
    return sum(r[1] for r in near) / len(near)


def auc(pos: list[float], neg: list[float]) -> float:
    """양성 점수가 음성보다 클 확률 (동점은 0.5)."""
    if not pos or not neg:
        return float("nan")
    wins = sum(1.0 if p > n else 0.5 if p == n else 0.0 for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


# ── 명령 ──


def capture(only: list[str]) -> None:
    from worker.collector.snapshot import CollectError, capture_url

    for s in _sites():
        d = SNAPS / s["id"]
        if (only and s["id"] not in only) or (not only and (d / "meta.json").exists()):
            continue
        try:
            capture_url(s["url"]).save(d)
            print(f"{s['id']}: ok", file=sys.stderr)
        except CollectError as e:
            print(f"{s['id']}: {e.code}", file=sys.stderr)


def _refs() -> list[tuple[str, bool, list[float]]]:
    cache_file = OUT / "embeddings.json"
    cached = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    sites = {s["id"]: s for s in _sites()}
    todo = [
        i for i in sorted(sites) if i not in cached and (SNAPS / i / "desktop" / "screenshot.png").exists()
    ]
    for i in range(0, len(todo), 8):
        batch = todo[i : i + 8]
        embs = embed(
            [_first_screen((SNAPS / sid / "desktop" / "screenshot.png").read_bytes()) for sid in batch]
        )
        cached.update(dict(zip(batch, embs, strict=True)))
    cache_file.write_text(json.dumps(cached))
    return [(sid, sites[sid]["group"] == "ai", e) for sid, e in sorted(cached.items()) if sid in sites]


def knn() -> str:
    refs = _refs()
    rows = [(sid, is_ai, ai_ratio(e, refs, sid)) for sid, is_ai, e in refs]
    ai = [r for _, a, r in rows if a]
    de = [r for _, a, r in rows if not a]
    acc = sum((r >= 0.5) == a for _, a, r in rows) / len(rows)
    with open(OUT / "embed_knn.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["site_id", "is_ai", "ai_ratio"])
        w.writerows(rows)
    return (
        f"## 근접도 (최근접 {K}개 중 AI 비율, 자기 제외)\n\n"
        f"사이트 {len(rows)}개 (AI {len(ai)}, 디자이너 {len(de)})\n\n"
        "| 항목 | 값 |\n| --- | --- |\n"
        f"| AI 사이트 평균 근접도 | {statistics.mean(ai):.2f} |\n"
        f"| 디자이너 사이트 평균 근접도 | {statistics.mean(de):.2f} |\n"
        f"| AUC (근접도로 AI 가르기) | {auc(ai, de):.2f} |\n"
        f"| 정확도 (근접도 ≥ 0.5 → AI) | {acc:.2f} |\n"
    )


def patch(ids: list[str]) -> str:
    from worker.collector.render import Renderer
    from worker.collector.schema import DESKTOP

    refs = _refs()
    by_id = {r[0]: r for r in refs}
    if not ids:  # 근접도가 높은(가장 'AI 같은') AI 사이트 5개
        scored = [(ai_ratio(e, refs, sid), sid) for sid, a, e in refs if a]
        ids = [sid for _, sid in sorted(scored, reverse=True)[:5]]

    nn_dist = statistics.median(1 - max(cosine(e, o[2]) for o in refs if o[0] != sid) for sid, _, e in refs)
    lines = [
        f"## 스타일 패치 전후 (사이트 {len(ids)}개)\n",
        f"기준: 사이트마다 가장 가까운 다른 사이트와의 코사인 거리 중앙값 = **{nn_dist:.3f}**\n",
        "| 사이트 | 근접도 전 → 후 | 패치 이동 거리 | 렌더 잡음 (원본 수집 vs 기준선) |",
        "| --- | --- | --- | --- |",
    ]
    moves, noise, before, after = [], [], [], []
    with Renderer() as r:
        for sid in ids:
            html = (SNAPS / sid / "desktop" / "page.html").read_text(encoding="utf-8")
            meta = json.loads((SNAPS / sid / "meta.json").read_text(encoding="utf-8"))
            base = r.render_html(html, meta["final_url"], DESKTOP).screenshot
            patched = r.render_html(html, meta["final_url"], DESKTOP, PILOT_CSS).screenshot
            e_base, e_patch = embed([_first_screen(base), _first_screen(patched)])
            b, a = ai_ratio(e_base, refs, sid), ai_ratio(e_patch, refs, sid)
            mv, nz = 1 - cosine(e_base, e_patch), 1 - cosine(by_id[sid][2], e_base)
            moves.append(mv)
            noise.append(nz)
            before.append(b)
            after.append(a)
            (OUT / "patch_shots").mkdir(parents=True, exist_ok=True)
            (OUT / "patch_shots" / f"{sid}_base.png").write_bytes(base)
            (OUT / "patch_shots" / f"{sid}_patched.png").write_bytes(patched)
            lines.append(f"| {sid} | {b:.1f} → {a:.1f} | {mv:.3f} | {nz:.3f} |")
    lines.append(
        f"| **평균** | {statistics.mean(before):.2f} → {statistics.mean(after):.2f} | "
        f"{statistics.mean(moves):.3f} | {statistics.mean(noise):.3f} |"
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capture")
    c.add_argument("only", nargs="*")
    sub.add_parser("knn")
    p = sub.add_parser("patch")
    p.add_argument("ids", nargs="*")
    a = ap.parse_args()
    if a.cmd == "capture":
        capture(a.only)
    elif a.cmd == "knn":
        print(knn())
    else:
        print(patch(a.ids))


if __name__ == "__main__":
    main()
