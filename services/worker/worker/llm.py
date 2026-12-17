"""공용 LLM 클라이언트 (PRD 9·15절, #92-6).

토큰 계획(planner #26)과 스크린샷 비전 판정(reference.vision #30)이 같은 클라이언트를 쓴다.
공급자·모델·키는 환경 변수로만 받는다 (LLM_PROVIDER·LLM_MODEL·LLM_API_KEY). 비어 있으면 get_client()가 None을
돌려주고, 부르는 쪽은 LLM 없이 진행할 수 있는 길을 둔다 (비전 판정은 사용자 확인, planner는 NOT_READY).

- 공급자: `gemini`(회의에서 정한 기본), `anthropic`, `openai` (모두 이미지 입력 지원).
  SDK 없이 httpx로 부른다 (워커 이미지를 가볍게)
- 오류 응답·시간 초과·연결 끊김·형식이 다른 응답은 모두 LlmError로 바꾼다. 부르는 쪽이 재요청할 수 있게
- 응답 텍스트만 돌려준다. JSON 스키마 검증과 재요청(최대 2회)은 부르는 쪽에서 한다 (14.9절)
- model_version은 결과(TokenPlan·restyles.model_version)에 기록할 '공급자/모델' 문자열
"""

from __future__ import annotations

import base64
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import httpx

from common.settings import get_settings

TIMEOUT_S = 60.0
MAX_TOKENS = 4096


class LlmError(RuntimeError):
    pass


class LlmClient(Protocol):
    model_version: str

    def complete(
        self,
        prompt: str,
        *,
        images: Sequence[bytes] = (),
        system: str | None = None,
        temperature: float = 1.0,
    ) -> str: ...


def _media_type(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    raise LlmError("지원하지 않는 이미지 형식 (png·jpeg·webp·gif)")


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


@dataclass
class _HttpClient:
    model: str
    api_key: str
    transport: httpx.BaseTransport | None = None  # 테스트용

    def _post(self, url: str, headers: dict, body: dict) -> dict:
        try:
            with httpx.Client(timeout=TIMEOUT_S, transport=self.transport) as c:
                r = c.post(url, headers=headers, json=body)
        except httpx.HTTPError as e:  # 시간 초과·연결 끊김
            raise LlmError(f"LLM 연결 실패 ({type(e).__name__}): {e}") from e
        if r.status_code >= 400:
            raise LlmError(f"LLM 호출 실패 {r.status_code}: {r.text[:300]}")
        try:
            return r.json()
        except ValueError as e:
            raise LlmError("LLM 응답이 JSON이 아님") from e


class AnthropicClient(_HttpClient):
    URL = "https://api.anthropic.com/v1/messages"

    @property
    def model_version(self) -> str:
        return f"anthropic/{self.model}"

    def complete(self, prompt, *, images=(), system=None, temperature=1.0) -> str:
        content: list[dict] = [
            {"type": "image", "source": {"type": "base64", "media_type": _media_type(b), "data": _b64(b)}}
            for b in images
        ]
        content.append({"type": "text", "text": prompt})
        body: dict = {
            "model": self.model,
            "max_tokens": MAX_TOKENS,
            "temperature": temperature,
            "messages": [{"role": "user", "content": content}],
        }
        if system:
            body["system"] = system
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}
        data = self._post(self.URL, headers, body)
        return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")


class OpenAIClient(_HttpClient):
    URL = "https://api.openai.com/v1/chat/completions"

    @property
    def model_version(self) -> str:
        return f"openai/{self.model}"

    def complete(self, prompt, *, images=(), system=None, temperature=1.0) -> str:
        content: list[dict] = [{"type": "text", "text": prompt}]
        content += [
            {"type": "image_url", "image_url": {"url": f"data:{_media_type(b)};base64,{_b64(b)}"}}
            for b in images
        ]
        messages = ([{"role": "system", "content": system}] if system else []) + [
            {"role": "user", "content": content}
        ]
        body = {"model": self.model, "temperature": temperature, "messages": messages}
        data = self._post(self.URL, {"Authorization": f"Bearer {self.api_key}"}, body)
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError) as e:
            raise LlmError("LLM 응답 형식이 예상과 다름") from e


class GeminiClient(_HttpClient):
    """Google Gemini API (generateContent). 키는 URL이 아니라 x-goog-api-key 헤더로 보낸다 (로그에 남지 않게).

    maxOutputTokens는 두지 않는다. 생각(thinking) 모델은 생각 토큰도 이 한도에 넣어 세서, 한도를 낮게 두면
    JSON이 중간에 잘린다. 응답 길이는 시간 제한(TIMEOUT_S)과 부르는 쪽의 시간 예산이 막는다.
    """

    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    @property
    def model_version(self) -> str:
        return f"gemini/{self.model}"

    def complete(self, prompt, *, images=(), system=None, temperature=1.0) -> str:
        parts: list[dict] = [{"inline_data": {"mime_type": _media_type(b), "data": _b64(b)}} for b in images]
        parts.append({"text": prompt})
        body: dict = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": temperature},
        }
        if system:
            body["system_instruction"] = {"parts": [{"text": system}]}
        url = self.URL.format(model=self.model.removeprefix("models/"))
        data = self._post(url, {"x-goog-api-key": self.api_key}, body)
        candidates = data.get("candidates") or []
        if not candidates:
            reason = (data.get("promptFeedback") or {}).get("blockReason", "후보 없음")
            raise LlmError(f"LLM이 응답을 내지 않음: {reason}")
        cand = candidates[0]
        # 생각 요약(thought: true)은 답이 아니다
        text = "".join(
            p.get("text", "") for p in (cand.get("content") or {}).get("parts") or [] if not p.get("thought")
        )
        if not text:
            raise LlmError(f"LLM 응답이 비어 있음: {cand.get('finishReason', '이유 모름')}")
        if cand.get("finishReason") == "MAX_TOKENS":
            raise LlmError("LLM 응답이 길이 한도에서 잘림")
        return text


_PROVIDERS: dict[str, type[_HttpClient]] = {
    "gemini": GeminiClient,
    "anthropic": AnthropicClient,
    "openai": OpenAIClient,
}


def get_client() -> LlmClient | None:
    """설정된 LLM 클라이언트. 공급자·모델·키 중 하나라도 비어 있으면 None."""
    s = get_settings()
    provider, model, key = (
        s.llm_provider.strip().lower(),
        s.llm_model.strip(),
        s.llm_api_key.get_secret_value(),
    )
    if not (provider and model and key):
        return None
    cls = _PROVIDERS.get(provider)
    if cls is None:
        raise LlmError(f"LLM_PROVIDER는 {', '.join(_PROVIDERS)} 중 하나 (지금: {provider})")
    return cls(model=model, api_key=key)
