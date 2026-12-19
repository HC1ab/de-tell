"""Playwright로 페이지를 띄워 DOM·계산된 스타일 트리·스크린샷을 만든다 (FR-01).

- 뷰포트: 데스크톱 1440px, 모바일 390px (device scale factor 1이라 스크린샷 픽셀 = CSS px)
- 전체 제한 시간 60초. 넘으면 TIMEOUT으로 실패하고 'HTML 업로드'를 안내한다
- 사설·루프백 주소로 가는 요청은 막는다 (SSRF 방지). 리다이렉트·하위 리소스도 포함
- 로그인이 필요한 페이지는 받지 않는다 (PRD 10.2, 13절)
"""

from __future__ import annotations

import json
import re
import socket
import time
from concurrent.futures import ThreadPoolExecutor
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
from worker.collector.upload import ZipSite
from worker.collector.urls import UPLOAD_HINT, CollectError, host_is_public, validate_url

__all__ = [
    "UPLOAD_HINT",
    "CollectError",
    "Snapshot",
    "ViewportCapture",
    "capture_url",
    "extract_tree",
    "validate_url",
]

DEFAULT_TIMEOUT_S = 60.0  # FR-01: 두 뷰포트 합쳐서
TIMEOUT_GRACE_S = 5.0  # 제한을 넘겨도 이 안에서는 반드시 성공이나 TIMEOUT으로 끝난다 (#113)
# 문서가 준비된 뒤 load 이벤트를 이만큼만 기다린다 (load가 60초 넘게 안 오는 사이트)
LOAD_WAIT_MAX_MS = 10_000
NETWORK_IDLE_MAX_MS = 5_000
SETTLE_MAX_MS = 10_000
EXTRACT_RESERVE_MS = 8_000  # settle이 남겨 둘 시간 (트리 추출·스크린샷)

_EXTRACT_JS = (Path(__file__).with_name("extract.js")).read_text(encoding="utf-8")

# 지연 로딩·스크롤 등장 효과를 끝까지 띄운 뒤 맨 위로 돌아와 애니메이션이 끝나길 기다린다.
_SETTLE_JS = """
async ({ maxSteps, stepWaitMs, settleMs, animWaitMs, budgetMs }) => {
  // budgetMs 안에서만 기다린다. 무거운 페이지에서도 수집 제한 시간을 넘기지 않게 (#113)
  const end = performance.now() + budgetMs;
  const left = () => Math.max(0, end - performance.now());
  const sleep = (ms) => new Promise((r) => setTimeout(r, Math.min(ms, left())));
  const height = () =>
    Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0);
  let y = 0;
  for (let i = 0; i < maxSteps && y < height() && left() > 0; i++) {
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


class _PublicOnlyGuard:
    """페이지가 보내는 모든 요청(리다이렉트·이미지·스크립트 포함)에서 내부 주소를 막는다."""

    def __init__(self) -> None:
        self._cache: dict[str, bool] = {}
        # 메인 프레임 이동(리다이렉트·meta refresh·location 변경)을 막았으면 그 주소. 수집을 실패로 끝내는 데 쓴다
        self.blocked_navigation: str | None = None
        # 요청 주소는 공개였는데 실제로 접속한 서버가 내부 주소였던 응답. 리다이렉트는 route 핸들러를 거치지 않아서,
        # 공개 주소가 302로 내부 주소로 넘기거나 DNS 답이 바뀌어도 여기서 잡는다 (SSRF)
        self.private_response: str | None = None

    def watch(self, ctx) -> None:
        ctx.on("response", self._on_response)

    def _on_response(self, response) -> None:
        if self.private_response:
            return
        try:
            addr = response.server_addr()
        except Exception:  # noqa: BLE001  # 응답이 이미 닫힌 경우 등. 서버 주소를 모르면 판정하지 않는다
            return
        if not addr or not addr.get("ipAddress"):  # 캐시·route가 직접 답한 응답
            return
        try:
            public = host_is_public(addr["ipAddress"].split("%")[0].strip("[]"))
        except (ValueError, socket.gaierror, UnicodeError):
            return
        if not public:
            self.private_response = response.url

    def check(self) -> None:
        if self.blocked_navigation or self.private_response:
            raise CollectError(
                "BLOCKED_ADDRESS", "페이지가 내부망·로컬 주소로 이동하려 해서 수집을 멈췄습니다."
            )

    def __call__(self, route: Route) -> None:
        parts = urlsplit(route.request.url)
        if parts.scheme in ("data", "blob"):
            route.continue_()
            return
        host = parts.hostname or ""
        allowed = parts.scheme in ("http", "https") and bool(host)
        if allowed:
            if host not in self._cache:
                try:
                    self._cache[host] = host_is_public(host)
                except (socket.gaierror, UnicodeError):
                    self._cache[host] = False
            allowed = self._cache[host]
        if allowed:
            route.continue_()
            return
        req = route.request
        if req.is_navigation_request() and req.frame.parent_frame is None:
            self.blocked_navigation = req.url
        route.abort("blockedbyclient")


# ───────────────────────── 결과 ─────────────────────────


@dataclass
class ViewportCapture:
    viewport: Viewport
    html: str
    tree: StyleTree
    screenshot: bytes
    timings: dict[str, float] = field(default_factory=dict)  # 단계별 소요 시간(초). 느린 사이트 분석용 (#113)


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


def extract_tree(page: Page, viewport: Viewport, url: str, budget_ms: float = 30_000) -> StyleTree:
    """이미 열린 페이지에서 스타일 트리를 뽑는다. 패치 재렌더(#22)도 이 함수를 쓴다.

    budget_ms를 넘기면 추출을 멈추고 TIMEOUT으로 끝낸다 (요소가 아주 많은 페이지, #113).
    """
    try:
        raw = page.evaluate(
            _EXTRACT_JS,
            {"props": list(STYLE_PROPS), "pseudoProps": list(PSEUDO_PROPS), "budgetMs": max(1, budget_ms)},
        )
    except PlaywrightError as exc:
        if "DETELL_TIMEOUT" in str(exc):
            raise CollectError("TIMEOUT", "페이지 요소가 너무 많아 제한 시간 안에 읽지 못했습니다.") from exc
        raise
    raw["page"].update(url=url, final_url=page.url, viewport=viewport.model_dump())
    return StyleTree.model_validate(raw)


def settle(page: Page, budget_ms: float = SETTLE_MAX_MS) -> None:
    """스크롤로 지연 로딩·등장 효과를 모두 띄우고 맨 위에서 애니메이션이 끝나길 기다린다 (최대 budget_ms)."""
    page.evaluate(
        _SETTLE_JS,
        {
            "maxSteps": 30,
            "stepWaitMs": 150,
            "settleMs": 500,
            "animWaitMs": 3000,
            "budgetMs": max(0, budget_ms),
        },
    )


def _capture_viewport(
    browser: Browser,
    url: str,
    vp: Viewport,
    deadline: float,
    allow_private: bool,
    site: ZipSite | None = None,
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
        guard = _PublicOnlyGuard()
        if not allow_private:
            ctx.route("**/*", guard)
            guard.watch(ctx)
        if site is not None:  # 나중에 등록한 라우트가 먼저 돈다: zip 주소는 여기서 답하고 나머지는 위 가드로
            ctx.route(site.pattern, site.handle)
        page = ctx.new_page()
        timings: dict[str, float] = {}
        mark = [time.monotonic()]

        def lap(name: str) -> None:
            now = time.monotonic()
            timings[name] = round(now - mark[0], 2)
            mark[0] = now

        try:
            # load를 기다리지 않고 문서가 준비되면 넘어간다. load는 아래에서 짧게만 기다린다 (#113)
            resp = page.goto(url, wait_until="domcontentloaded", timeout=_remaining_ms(deadline))
        except PlaywrightTimeout as exc:
            raise CollectError("TIMEOUT", "페이지 로딩이 제한 시간을 넘었습니다.") from exc
        except PlaywrightError as exc:
            if "ERR_BLOCKED_BY_CLIENT" in str(exc):
                raise CollectError(
                    "BLOCKED_ADDRESS", "내부망·로컬 주소로 이동하는 페이지는 수집할 수 없습니다."
                ) from exc
            raise CollectError("NAVIGATION_FAILED", "페이지를 열지 못했습니다.") from exc
        lap("goto")

        status = resp.status if resp else None
        if status in (401, 407):
            raise CollectError("LOGIN_REQUIRED", "로그인이 필요한 페이지는 수집하지 않습니다.")
        if status and status >= 400:
            raise CollectError("HTTP_ERROR", f"페이지가 오류를 돌려줬습니다 (HTTP {status}).")

        try:
            page.wait_for_load_state("load", timeout=min(LOAD_WAIT_MAX_MS, _remaining_ms(deadline)))
            loaded = True
        except PlaywrightTimeout:
            loaded = False  # 계속 받는 리소스가 있다. 그때까지 그려진 상태로 진행한다
        lap("load")
        if loaded:  # load가 안 왔으면 네트워크가 조용해질 리도 없다
            try:
                page.wait_for_load_state(
                    "networkidle", timeout=min(NETWORK_IDLE_MAX_MS, _remaining_ms(deadline))
                )
            except PlaywrightTimeout:
                pass
        lap("networkidle")

        settle(page, min(SETTLE_MAX_MS, _remaining_ms(deadline) - EXTRACT_RESERVE_MS))
        lap("settle")

        # 공개 페이지가 meta refresh·스크립트로 내부 주소로 넘어가려 하면 가드가 막고 브라우저는 오류 페이지를 띄운다.
        # 오류 페이지를 수집 결과로 저장하지 않게 여기서 실패로 끝낸다.
        guard.check()
        if page.url.startswith("chrome-error://"):
            raise CollectError("NAVIGATION_FAILED", "페이지가 열 수 없는 주소로 이동했습니다.")

        probe = page.evaluate(_LOGIN_PROBE_JS)
        if probe["password"] > 0 and (_LOGIN_URL.search(urlsplit(page.url).path) or probe["textLen"] < 1500):
            raise CollectError("LOGIN_REQUIRED", "로그인이 필요한 페이지는 수집하지 않습니다.")

        lap("probe")
        _remaining_ms(deadline)
        html = page.content()
        lap("content")
        tree = extract_tree(page, vp, url, budget_ms=_remaining_ms(deadline))
        lap("extract")
        shot = page.screenshot(full_page=True, type="png", timeout=_remaining_ms(deadline))
        lap("screenshot")
        cap = ViewportCapture(viewport=vp, html=html, tree=tree, screenshot=shot, timings=timings)
        return cap, status, page.url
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
    browser: Browser | None = None,
    site: ZipSite | None = None,
) -> Snapshot:
    """URL 하나를 뷰포트별로 수집한다. 실패하면 CollectError.

    browser를 넘기면 그 브라우저를 쓰고 닫지 않는다 (같은 스레드에서 Playwright를 두 번 시작할 수 없어서).
    site를 넘기면 zip 업로드 사이트를 수집한다 (url은 무시하고 site.entry_url, #9).
    """
    start = time.monotonic()
    deadline = start + timeout_s
    url = site.entry_url if site is not None else validate_url(url, allow_private=allow_private)
    snap = Snapshot(url=url, final_url=url, status=None, elapsed_s=0.0)

    def keep(vp: Viewport, result: tuple[ViewportCapture, int | None, str]) -> None:
        cap, status, final_url = result
        snap.captures[vp.name] = cap
        if vp is viewports[0]:
            snap.status, snap.final_url = status, final_url

    if browser is not None:
        # 넘겨받은 브라우저(테스트)는 한 스레드에서만 쓸 수 있어 차례로 수집한다.
        # 남은 시간을 남은 뷰포트끼리 나눠, 앞 뷰포트가 다 써 버려 뒤 뷰포트가 굶지 않게 한다
        for i, vp in enumerate(viewports):
            now = time.monotonic()
            vp_deadline = now + (deadline - now) / (len(viewports) - i)
            keep(vp, _capture_viewport(browser, url, vp, vp_deadline, allow_private, site))
    else:
        # 뷰포트마다 브라우저를 따로 띄워 동시에 수집한다. 무거운 사이트는 뷰포트 하나에 20~30초가 걸려
        # 차례로 하면 60초(FR-01) 안에 둘 다 끝내기 어렵다 (#113). 둘 다 같은 마감 시각을 쓴다
        def one(vp: Viewport):
            with sync_playwright() as pw:
                own = pw.chromium.launch()
                try:
                    return _capture_viewport(own, url, vp, deadline, allow_private, site)
                finally:
                    own.close()

        with ThreadPoolExecutor(max_workers=len(viewports)) as pool:
            futures = [(vp, pool.submit(one, vp)) for vp in viewports]
            errors: list[BaseException] = []
            for vp, fut in futures:  # 데스크톱 오류를 먼저 보고한다
                try:
                    keep(vp, fut.result())
                except BaseException as exc:  # noqa: BLE001 - 다른 뷰포트도 끝까지 기다린 뒤 다시 던진다
                    errors.append(exc)
            if errors:
                raise errors[0]
    snap.elapsed_s = time.monotonic() - start
    return snap
