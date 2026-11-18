"""API 공통 오류 형식.

모든 오류 응답은 같은 모양이다. 화면은 code로 분기하고, message·hint는 그대로 보여 주면 된다.

    {"error": {"code": "BLOCKED_ADDRESS", "message": "내부망·로컬 주소는 수집할 수 없습니다.", "hint": null}}
"""

from __future__ import annotations


class AppError(Exception):
    def __init__(
        self, status: int, code: str, message: str, hint: str | None = None, details: dict | None = None
    ):
        super().__init__(f"{code}: {message}")
        self.status = status
        self.code = code
        self.message = message
        self.hint = hint
        self.details = details

    def body(self) -> dict:
        err: dict = {"code": self.code, "message": self.message, "hint": self.hint}
        if self.details:
            err["details"] = self.details
        return {"error": err}


class NotFound(AppError):
    def __init__(self, what: str):
        super().__init__(404, "NOT_FOUND", f"{what}을(를) 찾을 수 없습니다.")
