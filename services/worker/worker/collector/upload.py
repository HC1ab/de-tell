"""HTML·CSS zip 업로드 (FR-02, #9).

업로드한 zip을 **가짜 주소 `https://upload.detell.invalid/…`**에서 내려 주는 사이트처럼 띄워, URL 수집과 같은 수집기로
스냅샷을 만든다. 로컬 서버를 띄우지 않고 Playwright 라우팅으로 zip 안 파일을 바로 돌려준다.

- 주소가 매번 같아서 재렌더(#22)·파이프라인(#35)도 같은 방식으로 다시 띄울 수 있다
- `.invalid`는 실제로 존재할 수 없는 도메인이라 밖으로 나가는 일이 없다
- 그 밖의 요청(CDN 글꼴 등)은 URL 수집과 똑같이 공개 주소만 허용한다. 업로드한 HTML로 내부망을 찌를 수 없다

이 모듈은 Playwright 없이도 불러올 수 있다 (API가 업로드를 바로 검사할 때 쓴다).
"""

from __future__ import annotations

import io
import mimetypes
import posixpath
import stat
import zipfile
import zlib
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit

from worker.collector.urls import UPLOAD_HINT, CollectError

ORIGIN = "https://upload.detell.invalid"

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 압축된 업로드
MAX_TOTAL_BYTES = 100 * 1024 * 1024  # 압축 푼 전체 (zip 폭탄 방지)
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_FILES = 2000

ALLOWED_EXT = {
    ".html", ".htm", ".css", ".js", ".mjs", ".json", ".map", ".txt", ".xml", ".webmanifest",
    ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".ico", ".bmp",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".mp4", ".webm",
}  # fmt: skip
_SKIP_PREFIXES = ("__MACOSX/",)
_SKIP_NAMES = {".DS_Store", "Thumbs.db"}


def upload_error(code: str, message: str) -> CollectError:
    return CollectError(code, message)


@dataclass
class ZipSite:
    """압축을 푼 사이트. files 키는 zip 안 경로 ('mysite/css/a.css')."""

    files: dict[str, bytes]
    entry: str  # 진입 HTML 경로
    skipped: list[str] = field(default_factory=list)  # 허용하지 않은 확장자라 뺀 파일
    missing: list[str] = field(default_factory=list)  # 페이지가 요청했지만 zip에 없던 파일

    @property
    def entry_url(self) -> str:
        return f"{ORIGIN}/{self.entry}"

    @property
    def pattern(self) -> str:
        return f"{ORIGIN}/**"

    def resolve(self, url: str) -> str | None:
        """요청 주소 → zip 안 경로. 사이트가 하위 폴더에 있는데 '/css/a.css'처럼 루트 기준으로 부르면 폴더 안에서도 찾는다."""
        path = posixpath.normpath(unquote(urlsplit(url).path)).lstrip("/")
        if path in ("", "."):
            return self.entry
        candidates = [path, posixpath.join(path, "index.html")]
        root = posixpath.dirname(self.entry)
        if root:
            candidates += [posixpath.join(root, path), posixpath.join(root, path, "index.html")]
        hit = next((c for c in candidates if c in self.files), None)
        if (
            hit is None
        ):  # 윈도우에서 만든 사이트는 대소문자가 섞여 있어도 동작했다 ('Img/Logo.PNG' ↔ 'img/logo.png')
            lower = {k.lower(): k for k in self.files}
            hit = next((lower[c.lower()] for c in candidates if c.lower() in lower), None)
        return hit

    def handle(self, route) -> None:
        """Playwright route 핸들러: zip 안 파일을 돌려준다."""
        key = self.resolve(route.request.url)
        if key is None:
            self.missing.append(urlsplit(route.request.url).path)
            route.fulfill(status=404, body=b"")
            return
        ctype = mimetypes.guess_type(key)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
            ctype += "; charset=utf-8"
        route.fulfill(status=200, body=self.files[key], content_type=ctype)


def _safe_path(name: str) -> str | None:
    """zip 안 이름 → 정리한 상대 경로. 밖으로 나가는 경로면 None."""
    name = name.replace("\\", "/")
    if name.startswith("/") or (len(name) > 1 and name[1] == ":"):
        return None
    norm = posixpath.normpath(name)  # 'a/./b' → 'a/b', 'a/../../b' → '../b'
    if norm == ".." or norm.startswith("../"):
        return None
    return norm


def _pick_entry(paths: list[str]) -> str | None:
    """진입 HTML: 가장 얕은 index.html → (없으면) 가장 얕은 .html. 같은 깊이면 이름순."""
    htmls = [p for p in paths if p.lower().endswith((".html", ".htm"))]
    if not htmls:
        return None
    index = [p for p in htmls if posixpath.basename(p).lower() in ("index.html", "index.htm")]
    pool = index or htmls
    return min(pool, key=lambda p: (p.count("/"), p))


def read_zip(data: bytes) -> ZipSite:
    """업로드한 zip을 검사하고 메모리에 푼다. 문제가 있으면 CollectError(INVALID_ZIP 등)."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise upload_error(
            "ZIP_TOO_LARGE", f"zip 파일은 {MAX_UPLOAD_BYTES // 1024 // 1024}MB까지 올릴 수 있습니다."
        )
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise upload_error("INVALID_ZIP", "zip 파일을 열 수 없습니다.") from exc

    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > MAX_FILES:
        raise upload_error("TOO_MANY_FILES", f"파일은 {MAX_FILES}개까지 넣을 수 있습니다.")
    if sum(i.file_size for i in infos) > MAX_TOTAL_BYTES:
        raise upload_error(
            "ZIP_TOO_LARGE", f"압축을 푼 크기는 {MAX_TOTAL_BYTES // 1024 // 1024}MB까지입니다."
        )

    files: dict[str, bytes] = {}
    skipped: list[str] = []
    for info in infos:
        path = _safe_path(info.filename)
        if path is None:
            raise upload_error("UNSAFE_PATH", f"zip 밖을 가리키는 경로가 있습니다: {info.filename}")
        if stat.S_ISLNK(info.external_attr >> 16):
            raise upload_error("UNSAFE_PATH", f"심볼릭 링크는 넣을 수 없습니다: {info.filename}")
        if path.startswith(_SKIP_PREFIXES) or posixpath.basename(path) in _SKIP_NAMES:
            continue
        if posixpath.splitext(path)[1].lower() not in ALLOWED_EXT:
            skipped.append(path)
            continue
        if info.file_size > MAX_FILE_BYTES:
            raise upload_error(
                "ZIP_TOO_LARGE", f"{MAX_FILE_BYTES // 1024 // 1024}MB가 넘는 파일이 있습니다: {path}"
            )
        if info.flag_bits & 0x1:
            raise upload_error(
                "INVALID_ZIP", "암호가 걸린 zip은 열 수 없습니다. 암호 없이 다시 압축해 주세요."
            )
        try:
            content = zf.read(
                info
            )  # 선언한 크기까지만 풀고 CRC를 확인한다 (헤더를 속인 zip 폭탄도 여기서 걸림)
        except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError, OSError) as exc:
            raise upload_error(
                "INVALID_ZIP", f"zip 파일이 손상되었거나 지원하지 않는 압축 방식입니다: {path}"
            ) from exc
        if len(content) != info.file_size:
            raise upload_error("INVALID_ZIP", "zip 파일이 손상되었습니다.")
        files[path] = content

    entry = _pick_entry(sorted(files))
    if entry is None:
        raise upload_error("NO_HTML", "zip 안에 HTML 파일이 없습니다. index.html을 넣어 주세요.")
    return ZipSite(files=files, entry=entry, skipped=skipped)


__all__ = ["ORIGIN", "UPLOAD_HINT", "ZipSite", "read_zip"]
