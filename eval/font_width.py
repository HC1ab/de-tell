"""config/fonts.yaml pool 글꼴의 글자 폭 지표를 Chromium으로 잰다 (PRD 14.6절, #17).

    python eval/font_width.py            # 잰 값을 출력
    python eval/font_width.py --write    # fonts.yaml의 width·latin_width를 고쳐 쓴다

Google Fonts CSS로 글꼴을 받아 같은 문장을 100px로 그린 폭 / (글자 수 × 100). 원본과 폭이 비슷한 글꼴을 먼저
고르면 교체 뒤 줄바꿈이 덜 바뀌어 보존 검증(#28)을 덜 깨뜨린다.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from urllib.parse import quote_plus

import yaml
from playwright.sync_api import sync_playwright

FONTS = Path(__file__).resolve().parents[1] / "config" / "fonts.yaml"
KO = "다람쥐 헌 쳇바퀴에 타고파 키스의 고유조건은 입술끼리 만나야 하고"
EN = "The quick brown fox jumps over the lazy dog 0123456789"
SIZE = 100

_MEASURE_JS = """
async ({ family, ko, en, size }) => {
  await document.fonts.load(`${size}px "${family}"`, ko + en);
  const ok = document.fonts.check(`${size}px "${family}"`, ko);
  const ctx = document.createElement("canvas").getContext("2d");
  ctx.font = `${size}px "${family}"`;
  return { ok, ko: ctx.measureText(ko).width, en: ctx.measureText(en).width };
}
"""


def measure(families: list[str]) -> dict[str, tuple[float, float] | None]:
    css = "&".join(f"family={quote_plus(f)}" for f in families)
    html = f'<html><head><link rel="stylesheet" href="https://fonts.googleapis.com/css2?{css}&display=block"></head><body></body></html>'
    out: dict[str, tuple[float, float] | None] = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_content(html, wait_until="networkidle")
        for fam in families:
            r = page.evaluate(_MEASURE_JS, {"family": fam, "ko": KO, "en": EN, "size": SIZE})
            ko_chars = len(KO.replace(" ", "")) + KO.count(" ") * 0.25  # 공백은 대략 1/4 em
            out[fam] = (
                (round(r["ko"] / (ko_chars * SIZE), 3), round(r["en"] / (len(EN) * SIZE), 3))
                if r["ok"]
                else None
            )
        browser.close()
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="fonts.yaml에 기록")
    args = ap.parse_args()
    text = FONTS.read_text(encoding="utf-8")
    pool = yaml.safe_load(text)["pool"]
    result = measure([f["family"] for f in pool])
    for fam, v in result.items():
        print(f"{fam:20s} {v if v else '받지 못함'}")
    if args.write:
        for fam, v in result.items():
            if not v:
                continue
            pat = re.compile(
                rf"(- family: {re.escape(fam)}\n(?:    .*\n)*?    width: )\S+(\n    latin_width: )\S+"
            )
            text = pat.sub(rf"\g<1>{v[0]}\g<2>{v[1]}", text, count=1)
        FONTS.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
