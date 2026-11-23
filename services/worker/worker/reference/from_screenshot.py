"""참고 디자인 스타일 DNA 추출: 스크린샷 1~3장 (PRD 10.2절, FR-10). 담당: #30

색은 픽셀 k-means, 글꼴 분류·모양 등급은 비전 LLM이 판정만 한다.

- 색: 장마다 같은 픽셀 수로 줄여(최근접 표본, 색을 섞지 않음) 합친 뒤 OKLab에서 k-means (k-means++, 고정 시드).
  군집 대표색은 그 군집에서 가장 많이 나온 실제 픽셀 색.
  비슷한 색은 합치고 면적 순으로 최대 max_colors개. 역할은 면적·대비·채도로 추정
- 글꼴·모양: worker.reference.vision (LLM 미설정이면 비워 두고 사용자가 확인 화면에서 고름)
- 여백 밀도: 배경색에 가까운 픽셀 비율 → 등급 (MVP는 표시만)
기준값은 config/style.yaml의 palette·screenshot.
"""

from __future__ import annotations

import io

import numpy as np
from PIL import Image

from worker.contracts.dna import DnaSource, PaletteColor, StyleDna
from worker.contracts.style import Density
from worker.reference.vision import VisionJudge, get_judge, judge_style
from worker.utils.color import contrast, delta_e, is_chromatic
from worker.utils.config import load_yaml
from worker.utils.style_axes import free_font_candidates

# ───────────── sRGB ↔ OKLab (Björn Ottosson) ─────────────

_M1 = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ]
)
_M2 = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ]
)


def srgb_to_oklab(rgb: np.ndarray) -> np.ndarray:
    """(N, 3) 0~255 → (N, 3) OKLab."""
    c = rgb / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return np.cbrt(lin @ _M1.T) @ _M2.T


def oklab_to_srgb(lab: np.ndarray) -> np.ndarray:
    lms = (lab @ np.linalg.inv(_M2).T) ** 3
    lin = lms @ np.linalg.inv(_M1).T
    c = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.clip(lin, 0, None) ** (1 / 2.4) - 0.055)
    return np.clip(np.round(c * 255), 0, 255)


def _hex(rgb: np.ndarray) -> str:
    r, g, b = (int(v) for v in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


# ───────────── k-means ─────────────


def kmeans(x: np.ndarray, k: int, iters: int = 25, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """(중심, 라벨). k-means++ 초기화."""
    rng = np.random.default_rng(seed)
    k = min(k, len(np.unique(x, axis=0)))
    centers = [x[rng.integers(len(x))]]
    for _ in range(1, k):
        d = np.min(((x[:, None, :] - np.array(centers)[None]) ** 2).sum(-1), axis=1)
        centers.append(x[rng.choice(len(x), p=d / d.sum())] if d.sum() > 0 else x[rng.integers(len(x))])
    c = np.array(centers)
    labels = np.zeros(len(x), dtype=int)
    for _ in range(iters):
        labels = ((x[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
        new = np.array([x[labels == i].mean(0) if np.any(labels == i) else c[i] for i in range(k)])
        if np.allclose(new, c):
            break
        c = new
    return c, labels


def _pixels(images: list[bytes], per_image: int) -> np.ndarray:
    out = []
    for data in images:
        img = Image.open(io.BytesIO(data)).convert("RGB")
        scale = (per_image / (img.width * img.height)) ** 0.5
        if scale < 1:
            # 최근접 표본: 보간(BILINEAR 등)은 글자 획과 배경을 섞어 순수한 글자색 픽셀을 없앤다
            img = img.resize(
                (max(1, int(img.width * scale)), max(1, int(img.height * scale))),
                Image.Resampling.NEAREST,
            )
        out.append(np.asarray(img, dtype=float).reshape(-1, 3))
    return np.concatenate(out)


def _assign_roles(colors: list[tuple[str, float]], chroma_min: float) -> list[str]:
    """면적 순 색 목록 → 역할. 배경 = 가장 넓은 색, 글자 = 배경과 대비가 가장 큰 무채색 계열,
    주색 = 가장 넓은 유채색, 강조색 = 다음 유채색, 표면 = 남은 색 중 배경과 가까운 것."""
    roles = ["other"] * len(colors)
    if not colors:
        return roles
    roles[0] = "background"
    bg = colors[0][0]
    rest = [i for i in range(1, len(colors))]
    neutral = [i for i in rest if not is_chromatic(colors[i][0], chroma_min)]
    if neutral:
        t = max(neutral, key=lambda i: contrast(colors[i][0], bg))
        roles[t] = "text"
    chroma = [i for i in rest if roles[i] == "other" and is_chromatic(colors[i][0], chroma_min)]
    for i, role in zip(chroma, ("primary", "accent"), strict=False):
        roles[i] = role
    left = [i for i in rest if roles[i] == "other"]
    if left:
        roles[min(left, key=lambda i: delta_e(colors[i][0], bg))] = "surface"
    return roles


def _fold_mixtures(hexes: list[str], counts: np.ndarray, tol: float) -> np.ndarray:
    """두 색의 경계·글자 안티에일리어싱으로 생긴 '섞인 색' 군집을 더 큰 쪽 끝 색에 합친다.

    OKLab에서 더 큰 두 군집을 잇는 선분에 tol 이내로 붙어 있으면 섞인 색으로 본다 (실제 색이 아님).
    가장 어둡거나 밝은 글자색처럼 끝에 있는 색은 선분 위에 있지 않아 남는다.
    """
    counts = counts.copy()
    lab = srgb_to_oklab(np.array([[int(h[i : i + 2], 16) for i in (1, 3, 5)] for h in hexes], dtype=float))
    order = list(np.argsort(counts))  # 작은 것부터
    for idx, c in enumerate(order):
        bigger = [j for j in order[idx + 1 :] if counts[j] > counts[c]]
        best = None
        for a in range(len(bigger)):
            for b in range(a + 1, len(bigger)):
                p, q = lab[bigger[a]], lab[bigger[b]]
                seg = q - p
                t = float(np.clip(np.dot(lab[c] - p, seg) / max(np.dot(seg, seg), 1e-12), 0, 1))
                if 0 < t < 1 and np.linalg.norm(lab[c] - (p + t * seg)) <= tol:
                    best = bigger[a] if t < 0.5 else bigger[b]
                    break
            if best is not None:
                break
        if best is not None:
            counts[best] += counts[c]
            counts[c] = 0
    return counts


def extract_palette(images: list[bytes]) -> tuple[list[PaletteColor], float]:
    """(대표색 목록, 배경색에 가까운 픽셀 비율)."""
    cfg = load_yaml("style.yaml")
    pal, shot = cfg["palette"], cfg["screenshot"]
    rgb = _pixels(images, shot["pixels_per_image"])
    lab = srgb_to_oklab(rgb)
    centers, labels = kmeans(lab, shot["k"], seed=shot["seed"])
    counts = np.bincount(labels, minlength=len(centers)).astype(float)
    # 군집 대표색은 평균 대신 가장 많이 나온 실제 픽셀 색 (글자·경계의 안티에일리어싱 섞임에 끌리지 않게)
    hexes = []
    for i in range(len(centers)):
        members = rgb[labels == i]
        if len(members):
            colors, n = np.unique(members, axis=0, return_counts=True)
            hexes.append(_hex(colors[n.argmax()]))
        else:
            hexes.append(_hex(oklab_to_srgb(centers[i : i + 1])[0]))

    counts = _fold_mixtures(hexes, counts, shot["mix_tolerance"])
    merged: list[list] = []  # [hex, count]
    for i in np.argsort(-counts):
        if counts[i] <= 0:
            continue
        for m in merged:
            if delta_e(m[0], hexes[i]) < pal["merge_delta_e"]:
                m[1] += counts[i]
                break
        else:
            merged.append([hexes[i], counts[i]])
    merged.sort(key=lambda m: -m[1])
    total = counts.sum()
    colors = [(h, c / total) for h, c in merged][: pal["max_colors"]]
    roles = _assign_roles(colors, pal["chromatic_min"])
    palette = [PaletteColor(hex=h, role=r, area=round(a, 4)) for (h, a), r in zip(colors, roles, strict=True)]
    whitespace = colors[0][1] if colors else 0.0
    return palette, whitespace


def _density(whitespace: float) -> Density:
    d = load_yaml("style.yaml")["screenshot"]["density"]
    if whitespace >= d["loose_min_ratio"]:
        return Density.LOOSE
    if whitespace <= d["tight_max_ratio"]:
        return Density.TIGHT
    return Density.NORMAL


def extract_from_screenshots(images: list[bytes], judge: VisionJudge | None = None) -> StyleDna:
    if not 1 <= len(images) <= 3:
        raise ValueError("참고 스크린샷은 1~3장")
    palette, whitespace = extract_palette(images)
    verdict = judge_style(images, judge if judge is not None else get_judge())
    fclass = verdict.font_class if verdict else None
    n_fonts = load_yaml("style.yaml")["dna"]["font_candidates"]
    return StyleDna(
        source=DnaSource.SCREENSHOT,
        palette=palette,
        font_class=fclass,
        font_candidates=free_font_candidates(fclass, limit=n_fonts) if fclass else [],
        radius=verdict.radius if verdict else None,
        shadow=verdict.shadow if verdict else None,
        density=_density(whitespace),
    )
