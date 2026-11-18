"""jsonb 컬럼을 pydantic 모델로 다루는 타입.

쓸 때 모델로 검증해 JSON으로 저장하고, 읽을 때 다시 모델로 돌려준다. 그래서 DB에 들어 있는 jsonb 구조가
worker.contracts의 계약과 항상 같다. 값을 제자리에서 고쳐도 변경이 추적되지 않으니 새 값을 대입한다.
"""

from __future__ import annotations

from typing import Any

from pydantic import TypeAdapter
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeDecorator


class PydanticJSONB(TypeDecorator):
    impl = JSONB
    cache_ok = True

    def __init__(self, tp: Any) -> None:
        super().__init__()
        self.tp = tp
        self._adapter = TypeAdapter(tp)

    def process_bind_param(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        return self._adapter.dump_python(self._adapter.validate_python(value), mode="json")

    def process_result_value(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        return self._adapter.validate_python(value)
