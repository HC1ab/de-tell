"""Playwright로 페이지를 띄워 DOM·계산된 스타일 트리·스크린샷을 만든다 (FR-01).

- 뷰포트: 데스크톱 1440px, 모바일 390px (device scale factor 1이라 스크린샷 픽셀 = CSS px)
- 전체 제한 시간 60초. 넘으면 TIMEOUT으로 실패하고 'HTML 업로드'를 안내한다
- 사설·루프백 주소로 가는 요청은 막는다 (SSRF 방지). 리다이렉트·하위 리소스도 포함
- 로그인이 필요한 페이지는 받지 않는다 (PRD 10.2, 13절)
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Browser, Page, Route, sync_playwright
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from worker.collector.schema import (
    DESKTOP,
    MOBILE,
    PSEUDO_PROPS,
    SCHEMA_VERSION,
    STYLE_PROPS,
    StyleTree,
    Viewport,
)

DEFAULT_TIMEOUT_S = 60.0
NETWORK_IDLE_MAX_MS = 5_000

_EXTRACT_JS = (Path(__file__).with_name("extract.js")).read_text(encoding="utf-8")

# 지연 로딩·스크롤 등장 효과를 끝까지 띄운 뒤 맨 위로 돌아와 애니메이션이 끝나길 기다린다.
_SETTLE_JS = """
async ({ maxSteps, stepWaitMs, settleMs, animWaitMs }) => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const height = () =>
    Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0);
  let y = 0;
  for (let i = 0; i < maxSteps && y < height(); i++) {
    y += Math.max(200, window.innerHeight * 0.8);
    window.scrollTo(0, y);
    await sleep(stepWaitMs);
  }
  window.scrollTo(0, 0);
  await sleep(settleMs);
  await Promise.race([document.fonts.ready, sleep(2000)]);
  const running = document.getAnimations().filter((a) => {
    const t = a.effect && a.effect.getComputedTiming();
    return a.playState === "running" && t && Number.isFinite(t.endTime);
  });
  await Promise.race([Promise.allSettled(running.map((a) => a.finished)), sleep(animWaitMs)]);
}
"""

_LOGIN_PROBE_JS = """
() => {
  const pw = [...document.querySelectorAll('input[type="password"]')].filter((el) => {
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== "hidden";
  }).length;
  return { password: pw, textLen: (document.body ? document.body.innerText : "").trim().length };
}
"""

_LOGIN_URL = re.compile(r"(log-?in|sign-?in|auth|account|session|로그인)", re.IGNORECASE)

_MOBILE_UA = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
)

UPLOAD_HINT = "URL로 수집하지 못했습니다. HTML·CSS 파일(zip)을 올려 주세요."


class CollectError(Exception):
    """수집 실패. code로 원인을 구분하고, hint가 있으면 화면에 그대로 보여 준다."""

    SUGGEST_UPLOAD = {"TIMEOUT", "NAVIGATION_FAILED", "HTTP_ERROR", "LOGIN_REQUIRED"}

    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message

    @property
    def hint(self) -> str | None:
        return UPLOAD_HINT if self.code in self.SUGGEST_UPLOAD else None


# ───────────────────────── 주소 검사 ─────────────────────────


def _is_public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return ip.is_global and not ip.is_multicast


def _host_is_public(host: str) -> bool:
    try:
        return _is_public(ipaddress.ip_address(host))
    except ValueError:
        pass
    infos = socket.getaddrinfo(host, None)
    return bool(infos) and all(_is_public(ipaddress.ip_address(info[4][0].split("%")[0])) for info in infos)


def validate_url(url: str, *, allow_private: bool = False) -> str:
    """http(s) 공개 주소만 통과시킨다. allow_private는 테스트·업로드 파일(로컬 서버)용."""
    url = url.strip()
    parts = urlsplit(url)
    if allow_private and parts.scheme == "file":
        return url
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise CollectError("INVALID_URL", "http 또는 https 주소를 입력해 주세요.")
    if allow_private:
        return url
    try:
        public = _host_is_public(parts.hostname)
    except socket.gaierror as exc:
        raise CollectError("NAVIGATION_FAILED", f"주소를 찾을 수 없습니다: {parts.hostname}") from exc
    if not public:
        raise CollectError("BLOCKED_ADDRESS", "내부망·로컬 주소는 수집할 수 없습니다.")
    return url


class _PublicOnlyGuard:
    """페이지가 보내는 모든 요청(리다이렉트·이미지·스크립트 포함)에서 내부 주소를 막는다."""

    def __init__(self) -> None:
        self._cache: dict[str, bool] = {}

    def __call__(self, route: Route) -> None:
        parts = urlsplit(route.request.url)
        if parts.scheme in ("data", "blob"):
            route.continue_()
            return
        host = parts.hostname or ""
        if parts.scheme not in ("http", "https") or not host:
            route.abort("blockedbyclient")
            return
        if host not in self._cache:
            try:
                self._cache[host] = _host_is_public(host)
            except (socket.gaierror, UnicodeError):
                self._cache[host] = False
        if self._cache[host]:
            route.continue_()
        else:
            route.abort("blockedbyclient")


# ───────────────────────── 결과 ─────────────────────────


@dataclass
class ViewportCapture:
    viewport: Viewport
    html: str
    tree: StyleTree
    screenshot: bytes


@dataclass
class Snapshot:
    url: str
    final_url: str
    status: int | None
    elapsed_s: float
    captures: dict[str, ViewportCapture] = field(default_factory=dict)

    def save(self, out_dir: Path) -> Path:
        """로컬 디렉터리에 저장한다. DB·객체 저장소 저장은 #6·#21 이후 연결."""
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, cap in self.captures.items():
            d = out_dir / name
            d.mkdir(exist_ok=True)
            (d / "page.html").write_text(cap.html, encoding="utf-8")
            (d / "styles.json").write_text(cap.tree.model_dump_json(), encoding="utf-8")
            (d / "screenshot.png").write_bytes(cap.screenshot)
        meta = {
            "url": self.url,
            "final_url": self.final_url,
            "status": self.status,
            "elapsed_s": round(self.elapsed_s, 2),
            "schema_version": SCHEMA_VERSION,
            "viewports": {n: c.viewport.model_dump() for n, c in self.captures.items()},
        }
        (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return out_dir


# ───────────────────────── 수집 ─────────────────────────


def _remaining_ms(deadline: float) -> float:
    left = (deadline - time.monotonic()) * 1000
    if left <= 0:
        raise CollectError("TIMEOUT", "제한 시간 안에 페이지를 수집하지 못했습니다.")
    return left


def extract_tree(page: Page, viewport: Viewport, url: str) -> StyleTree:
    """이미 열린 페이지에서 스타일 트리를 뽑는다. 패치 재렌더(#22)도 이 함수를 쓴다."""
    raw = page.evaluate(_EXTRACT_JS, {"props": list(STYLE_PROPS), "pseudoProps": list(PSEUDO_PROPS)})
    raw["page"].update(url=url, final_url=page.url, viewport=viewport.model_dump())
    return StyleTree.model_validate(raw)


def settle(page: Page) -> None:
    """스크롤로 지연 로딩·등장 효과를 모두 띄우고 맨 위에서 애니메이션이 끝나길 기다린다 (최대 약 10초)."""
    page.evaluate(_SETTLE_JS, {"maxSteps": 30, "stepWaitMs": 150, "settleMs": 500, "animWaitMs": 3000})


def _capture_viewport(
    browser: Browser, url: str, vp: Viewport, deadline: float, allow_private: bool
) -> tuple[ViewportCapture, int | None, str]:
    ctx = browser.new_context(
        viewport={"width": vp.width, "height": vp.height},
        device_scale_factor=1,
        is_mobile=vp.is_mobile,
        has_touch=vp.is_mobile,
        user_agent=_MOBILE_UA if vp.is_mobile else None,
        locale="ko-KR",
        service_workers="block",
    )
    try:
        if not allow_private:
            ctx.route("**/*", _PublicOnlyGuard())
        page = ctx.new_page()
        try:
            resp = page.goto(url, wait_until="load", timeout=_remaining_ms(deadline))
        except PlaywrightTimeout as exc:
            raise CollectError("TIMEOUT", "페이지 로딩이 제한 시간을 넘었습니다.") from exc
        except PlaywrightError as exc:
            if "ERR_BLOCKED_BY_CLIENT" in str(exc):
                raise CollectError(
                    "BLOCKED_ADDRESS", "내부망·로컬 주소로 이동하는 페이지는 수집할 수 없습니다."
                ) from exc
            raise CollectError("NAVIGATION_FAILED", "페이지를 열지 못했습니다.") from exc

        status = resp.status if resp else None
        if status in (401, 407):
            raise CollectError("LOGIN_REQUIRED", "로그인이 필요한 페이지는 수집하지 않습니다.")
        if status and status >= 400:
            raise CollectError("HTTP_ERROR", f"페이지가 오류를 돌려줬습니다 (HTTP {status}).")

        try:
            page.wait_for_load_state("networkidle", timeout=min(NETWORK_IDLE_MAX_MS, _remaining_ms(deadline)))
        except PlaywrightTimeout:
            pass  # 계속 요청을 보내는 페이지도 있다. load 이후 상태로 진행한다.

        _remaining_ms(deadline)
        settle(page)

        probe = page.evaluate(_LOGIN_PROBE_JS)
        if probe["password"] > 0 and (_LOGIN_URL.search(urlsplit(page.url).path) or probe["textLen"] < 1500):
            raise CollectError("LOGIN_REQUIRED", "로그인이 필요한 페이지는 수집하지 않습니다.")

        _remaining_ms(deadline)
        html = page.content()
        tree = extract_tree(page, vp, url)
        shot = page.screenshot(full_page=True, type="png", timeout=_remaining_ms(deadline))
        return ViewportCapture(viewport=vp, html=html, tree=tree, screenshot=shot), status, page.url
    except PlaywrightTimeout as exc:
        raise CollectError("TIMEOUT", "제한 시간 안에 페이지를 수집하지 못했습니다.") from exc
    finally:
        ctx.close()


def capture_url(
    url: str,
    *,
    viewports: tuple[Viewport, ...] = (DESKTOP, MOBILE),
    timeout_s: float = DEFAULT_TIMEOUT_S,
    allow_private: bool = False,
) -> Snapshot:
    """URL 하나를 뷰포트별로 수집한다. 실패하면 CollectError."""
    start = time.monotonic()
    deadline = start + timeout_s
    url = validate_url(url, allow_private=allow_private)
    snap = Snapshot(url=url, final_url=url, status=None, elapsed_s=0.0)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for vp in viewports:
                cap, status, final_url = _capture_viewport(browser, url, vp, deadline, allow_private)
                snap.captures[vp.name] = cap
                if vp is viewports[0]:
                    snap.status, snap.final_url = status, final_url
        finally:
            browser.close()
    snap.elapsed_s = time.monotonic() - start
    return snap
