"""참고 디자인 가드 테스트(13절)의 스크린샷 입력 만들기 (#5).

    python eval/capture_references.py            # input=screenshot인 사례 → data/references/<case_id>/1.jpg, 2.jpg
    python eval/capture_references.py --all      # URL 사례도 함께 (비교용)

- 목록: datasets/reference_cases.csv
- 스크린샷은 저장소에 넣지 않는다 (.gitignore의 /data/). 같은 조건으로 다시 찍을 수 있게 뷰포트·스크롤 위치를 고정한다
- 10.2절 입력 조건: 1~3장, 로그인 없는 공개 페이지. 첫 화면과 한 화면 아래 2장을 찍는다
"""

from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "datasets" / "reference_cases.csv"
OUT = ROOT / "data" / "references"
VIEWPORT = {"width": 1440, "height": 900}


# 이벤트·쿠키 팝업 닫기 버튼 (스크린샷에서 페이지를 가린다)
_CLOSE = re.compile(
    r"^\s*((닫기|close)\s*[x×]?|오늘\s*(하루|은)?\s*(그만\s*보기|열지\s*않음|보지\s*않기)|[x×])\s*$", re.I
)


def _close_popups(page) -> None:
    """페이지와 iframe(카페24 팝업 등) 안의 닫기 버튼을 누른다."""
    for _ in range(3):
        closed = False
        for frame in page.frames:
            try:
                frame.get_by_text(_CLOSE).locator("visible=true").first.click(timeout=1_000)
                closed = True
                break
            except Exception:  # noqa: BLE001, S112 - 이 프레임에는 닫을 팝업이 없음
                continue
        if not closed:
            break
        page.wait_for_timeout(500)
    # 닫기 버튼을 못 찾은 쇼핑몰 빌더 팝업(iframe src에 popup)은 숨긴다
    page.evaluate(
        "document.querySelectorAll('iframe[src*=\"popup\"]').forEach(f => (f.closest('div') || f).style.display = 'none')"
    )


def main() -> None:
    from playwright.sync_api import sync_playwright

    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="URL 사례도 찍는다")
    args = ap.parse_args()

    cases = [
        c for c in csv.DictReader(CASES.open(encoding="utf-8")) if args.all or c["input"] == "screenshot"
    ]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for c in cases:
            page = browser.new_page(viewport=VIEWPORT)
            try:
                page.goto(c["reference"], wait_until="networkidle", timeout=45_000)
                page.wait_for_timeout(1_500)  # 첫 화면 애니메이션
                _close_popups(page)
                folder = OUT / c["case_id"]
                folder.mkdir(parents=True, exist_ok=True)
                shots: list[bytes] = []
                for i in range(2):
                    if i:  # 창 대신 내부 컨테이너가 스크롤되는 페이지도 있어 휠로 내린다
                        page.mouse.move(VIEWPORT["width"] / 2, VIEWPORT["height"] / 2)
                        page.mouse.wheel(0, VIEWPORT["height"])
                        page.wait_for_timeout(1_000)
                    shot = page.screenshot(type="jpeg", quality=85)
                    if shot in shots:  # 스크롤되지 않는 페이지는 한 장만
                        break
                    shots.append(shot)
                    (folder / f"{i + 1}.jpg").write_bytes(shot)
                print(f"{c['case_id']} {c['reference']} → {folder}")
            except Exception as e:  # noqa: BLE001 - 한 사례가 실패해도 나머지는 찍는다
                print(f"{c['case_id']} 실패: {e!r}")
            finally:
                page.close()
        browser.close()


if __name__ == "__main__":
    main()
