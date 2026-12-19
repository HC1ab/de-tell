"""CSS 패치 적용·재렌더 (#22).

저장해 둔 원본 DOM에 패치 스타일시트만 덧붙여 두 뷰포트로 다시 렌더하고, 스타일 트리·스크린샷을 돌려준다.
보존 검증(#28)·재진단 게이트(#37)·양방향 가드(#44)가 이 결과를 쓴다.

렌더 방식
- 라이브 사이트를 다시 열지 않고, 수집 때 저장한 **최종 DOM**(스크립트가 다 돈 상태)을 렌더한다.
  그래서 사이트가 바뀌어도 같은 원본으로 몇 번이든 비교할 수 있다
- 스크립트는 끈다. 이미 실행이 끝난 DOM이라 다시 돌리면 요소가 두 번 붙는 등 DOM이 바뀔 수 있다
- `<noscript>`는 지운다. 원본은 스크립트가 켜진 상태라 보이지 않던 내용이다
- `<base href>`로 상대 경로(CSS·이미지·글꼴)를 원래 주소 기준으로 불러온다
- 패치는 문서 맨 끝(`<body>` 마지막)에 `<style id="detell-patch">`로 넣어, 같은 우선순위면 원본의 어떤 스타일보다
  나중에 적용된다. 스타일 트리는 style 요소를 담지 않으므로 DOM 비교에는 영향이 없다
- 스타일시트로 덮을 수 없는 인라인 값(CssPatch.inline)은 그 요소의 style 속성에서 그 속성값만 바꾼다 (14.9절).
  요소·텍스트·다른 속성은 그대로라 보존 검증의 DOM 비교에 영향이 없다

비교할 때는 원본 수집 트리가 아니라 **빈 패치로 렌더한 기준선**(baseline)과 비교한다. 렌더 방식 차이가 아니라
패치 때문에 생긴 차이만 보게 하려는 것이다.

    with Renderer() as r:
        base = r.render(snapshot)                 # 기준선 (패치 없음)
        patched = r.render(snapshot, patch)        # 패치 적용
        check_preservation({k: v.tree for k, v in base.items()}, {k: v.tree for k, v in patched.items()})
"""

from __future__ import annotations

import re
import time
from html import escape

from playwright.sync_api import Browser, Playwright, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from worker.collector.schema import StyleTree
from worker.collector.snapshot import (
    _MOBILE_UA,
    Snapshot,
    ViewportCapture,
    _PublicOnlyGuard,
    extract_tree,
)
from worker.collector.upload import ZipSite
from worker.collector.urls import CollectError
from worker.contracts.tokens import CssPatch, InlineEdit

RENDER_TIMEOUT_S = 30.0
PATCH_STYLE_ID = "detell-patch"
RENDER_TIMEOUT = "RENDER_TIMEOUT"  # 수집 TIMEOUT과 달리 'zip을 올려 주세요' 안내가 붙지 않는다

_NOSCRIPT = re.compile(r"<noscript\b[^>]*>.*?</noscript\s*>", re.IGNORECASE | re.DOTALL)
# meta refresh는 스크립트를 꺼도 동작해서 렌더 도중 다른 페이지로 넘어갈 수 있다
_META_REFRESH = re.compile(r"<meta\b[^>]*http-equiv\s*=\s*[\"']?refresh[^>]*>", re.IGNORECASE)
_HEAD_OPEN = re.compile(r"<head\b[^>]*>", re.IGNORECASE)
_HAS_BASE = re.compile(r"<base\b[^>]*\bhref\s*=", re.IGNORECASE)

# 문서 맨 끝(body 마지막)에 넣어야 body 안의 <style>보다도 나중이 되어 같은 우선순위에서 이긴다
_INJECT_JS = """
({ css, id }) => {
  const s = document.createElement("style");
  s.id = id;
  s.textContent = css;
  (document.body || document.documentElement).appendChild(s);
}
"""

# 인라인 style의 그 속성값만 바꾼다. 원본 선언이 !important였으면 우선순위도 그대로 둔다
_INLINE_JS = """
(edits) => {
  let applied = 0;
  for (const { selector, property, value, important } of edits) {
    let el = null;
    try { el = document.querySelector(selector); } catch (e) { continue; }
    if (!el || !el.style) continue;
    el.style.setProperty(property, value, important ? "important" : "");
    applied++;
  }
  return applied;
}
"""

_SETTLE_JS = """
async ({ waitMs }) => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  await Promise.race([document.fonts.ready, sleep(2000)]);
  const running = document.getAnimations().filter((a) => {
    const t = a.effect && a.effect.getComputedTiming();
    return a.playState === "running" && t && Number.isFinite(t.endTime);
  });
  await Promise.race([Promise.allSettled(running.map((a) => a.finished)), sleep(waitMs)]);
}
"""


def prepare_html(html: str, base_url: str | None) -> str:
    """noscript·meta refresh를 지우고, base가 없으면 원래 주소를 base로 넣는다."""
    html = _META_REFRESH.sub("", _NOSCRIPT.sub("", html))
    if base_url and not _HAS_BASE.search(html):
        tag = f'<base href="{escape(base_url, quote=True)}">'
        m = _HEAD_OPEN.search(html)
        html = html[: m.end()] + tag + html[m.end() :] if m else f"<head>{tag}</head>" + html
    return html


class Renderer:
    """브라우저 하나를 열어 두고 여러 번 렌더한다. 파이프라인은 안·보정 회차마다 이걸 재사용한다."""

    def __init__(
        self,
        *,
        allow_private: bool = False,
        timeout_s: float = RENDER_TIMEOUT_S,
        browser: Browser | None = None,
        site: ZipSite | None = None,
    ) -> None:
        self.allow_private = allow_private  # 테스트·zip 업로드(로컬 서버)용
        self.timeout_s = timeout_s
        self._pw: Playwright | None = None
        self._browser: Browser | None = browser
        self._owns = browser is None  # 넘겨받은 브라우저는 닫지 않는다
        self.site = site  # zip 업로드 프로젝트면 하위 리소스를 zip에서 내려 준다 (#9)

    def __enter__(self) -> Renderer:
        if self._owns:
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch()
        return self

    def __exit__(self, *exc) -> None:
        if self._owns:
            if self._browser:
                self._browser.close()
            if self._pw:
                self._pw.stop()

    def render(self, snapshot: Snapshot, patch: CssPatch | None = None) -> dict[str, ViewportCapture]:
        """스냅샷의 모든 뷰포트를 렌더한다. patch가 없으면 기준선.

        주소는 뷰포트마다 수집 때 실제로 도착한 주소를 쓴다 (모바일만 m. 주소로 가는 사이트가 있다).
        """
        css = patch.css if patch else ""
        inline = patch.inline if patch else []
        return {
            name: self.render_html(
                cap.html, cap.tree.page.final_url or snapshot.final_url, cap.viewport, css, inline
            )
            for name, cap in snapshot.captures.items()
        }

    def render_html(
        self, html: str, base_url: str | None, viewport, css: str = "", inline: list[InlineEdit] | None = None
    ) -> ViewportCapture:
        assert self._browser is not None, "with Renderer() as r: 안에서 쓴다"
        deadline = time.monotonic() + self.timeout_s
        ctx = self._browser.new_context(
            viewport={"width": viewport.width, "height": viewport.height},
            device_scale_factor=1,
            is_mobile=viewport.is_mobile,
            has_touch=viewport.is_mobile,
            user_agent=_MOBILE_UA if viewport.is_mobile else None,
            locale="ko-KR",
            java_script_enabled=False,
            service_workers="block",
        )
        try:
            guard = _PublicOnlyGuard()
            if not self.allow_private:
                ctx.route("**/*", guard)
                guard.watch(ctx)
            if self.site is not None:
                ctx.route(self.site.pattern, self.site.handle)
            page = ctx.new_page()
            if base_url and base_url.startswith(("http://", "https://")):
                # 저장한 HTML을 원래 주소에서 내려 주는 것처럼 띄운다. 문서 출처가 원본과 같아서
                # 상대 경로·웹 글꼴(CORS)·쿠키 범위가 원본과 똑같이 동작한다. 하위 리소스는 실제로 받아 온다.
                body = prepare_html(html, None)
                page.route(
                    lambda u: u.split("#")[0] == base_url.split("#")[0],
                    lambda route: route.fulfill(
                        status=200, content_type="text/html; charset=utf-8", body=body
                    ),
                )
                page.goto(base_url, wait_until="load", timeout=_ms(deadline))
            else:  # file:// 픽스처나 주소 없는 HTML
                page.set_content(prepare_html(html, base_url), wait_until="load", timeout=_ms(deadline))
            if inline:
                page.evaluate(_INLINE_JS, [e.model_dump() for e in inline])
            if css:
                page.evaluate(_INJECT_JS, {"css": css, "id": PATCH_STYLE_ID})
            try:
                page.wait_for_load_state("networkidle", timeout=min(3000, _ms(deadline)))
            except PlaywrightTimeout:
                pass
            page.evaluate(_SETTLE_JS, {"waitMs": 3000})
            guard.check()  # 저장한 HTML이 부르는 하위 리소스가 내부 주소로 가면 결과로 쓰지 않는다
            tree = extract_tree(page, viewport, base_url or "about:blank")
            shot = page.screenshot(full_page=True, type="png", timeout=_ms(deadline))
            return ViewportCapture(viewport=viewport, html=page.content(), tree=tree, screenshot=shot)
        except PlaywrightTimeout as exc:
            raise CollectError(
                RENDER_TIMEOUT, "패치를 적용한 페이지를 제한 시간 안에 렌더하지 못했습니다."
            ) from exc
        finally:
            ctx.close()


def _ms(deadline: float) -> float:
    left = (deadline - time.monotonic()) * 1000
    if left <= 0:
        raise CollectError(RENDER_TIMEOUT, "패치를 적용한 페이지를 제한 시간 안에 렌더하지 못했습니다.")
    return left


def render_with_patch(snapshot: Snapshot, patch: CssPatch) -> dict[str, ViewportCapture]:
    """한 번만 렌더할 때. 여러 번이면 Renderer를 재사용한다."""
    with Renderer() as r:
        return r.render(snapshot, patch)


def style_diff(
    a: StyleTree, b: StyleTree, props: tuple[str, ...] | None = None
) -> dict[str, dict[str, tuple]]:
    """같은 선택자 요소끼리 계산된 스타일이 다른 곳. {선택자: {속성: (a값, b값)}}.

    패치가 무엇을 바꿨는지 확인하거나, 기준선 렌더가 원본 수집과 얼마나 같은지 볼 때 쓴다.
    """
    bmap = {n.selector: n for n in b.nodes}
    out: dict[str, dict[str, tuple]] = {}
    for n in a.nodes:
        m = bmap.get(n.selector)
        if m is None:
            continue
        keys = props or tuple(set(n.styles) | set(m.styles))
        diff = {k: (n.styles.get(k), m.styles.get(k)) for k in keys if n.styles.get(k) != m.styles.get(k)}
        if diff:
            out[n.selector] = diff
    return out
