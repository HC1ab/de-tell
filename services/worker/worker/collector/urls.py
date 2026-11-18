"""수집 주소 검사와 수집 오류 (Playwright 없이 쓰는 부분).

API가 요청을 받자마자 주소를 검사할 수 있게 따로 둔다. API 이미지에는 Playwright가 없다.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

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


def host_is_public(host: str) -> bool:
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
        public = host_is_public(parts.hostname)
    except socket.gaierror as exc:
        raise CollectError("NAVIGATION_FAILED", f"주소를 찾을 수 없습니다: {parts.hostname}") from exc
    if not public:
        raise CollectError("BLOCKED_ADDRESS", "내부망·로컬 주소는 수집할 수 없습니다.")
    return url
