"""공용 LLM 클라이언트 (#92-6). 실제 호출 없이 httpx MockTransport로 요청 모양만 본다."""

from __future__ import annotations

import json

import httpx
import pytest
from pydantic import SecretStr

from common.settings import get_settings
from worker import llm
from worker.reference import vision

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 8


def _transport(seen: dict, reply: dict) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=reply)

    return httpx.MockTransport(handle)


def test_anthropic_request_shape():
    seen: dict = {}
    c = llm.AnthropicClient(
        model="m1", api_key="k", transport=_transport(seen, {"content": [{"type": "text", "text": "{}"}]})
    )
    assert c.complete("판정", images=[PNG], system="sys", temperature=0) == "{}"
    assert seen["url"] == llm.AnthropicClient.URL and seen["headers"]["x-api-key"] == "k"
    body = seen["body"]
    assert body["model"] == "m1" and body["system"] == "sys" and body["temperature"] == 0
    img, text = body["messages"][0]["content"]
    assert img["source"]["media_type"] == "image/png" and text == {"type": "text", "text": "판정"}
    assert c.model_version == "anthropic/m1"


def test_openai_request_shape():
    seen: dict = {}
    reply = {"choices": [{"message": {"content": "ok"}}]}
    c = llm.OpenAIClient(model="m2", api_key="k", transport=_transport(seen, reply))
    assert c.complete("판정", images=[PNG]) == "ok"
    assert seen["headers"]["authorization"] == "Bearer k"
    text, img = seen["body"]["messages"][0]["content"]
    assert text["text"] == "판정" and img["image_url"]["url"].startswith("data:image/png;base64,")


def test_error_status_raises():
    t = httpx.MockTransport(lambda r: httpx.Response(429, text="rate limited"))
    with pytest.raises(llm.LlmError, match="429"):
        llm.AnthropicClient(model="m", api_key="k", transport=t).complete("x")


def test_unknown_image_type_raises():
    with pytest.raises(llm.LlmError):
        llm._media_type(b"not an image")


@pytest.fixture
def settings(monkeypatch):
    s = get_settings()
    for k, v in {"llm_provider": "", "llm_model": "", "llm_api_key": SecretStr("")}.items():
        monkeypatch.setattr(s, k, v)
    return s


def test_get_client_none_without_settings(settings):
    assert llm.get_client() is None
    assert vision.get_judge() is None  # 비전 판정도 같은 설정을 본다


def test_get_client_from_settings(settings, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "Anthropic")
    monkeypatch.setattr(settings, "llm_model", "m1")
    monkeypatch.setattr(settings, "llm_api_key", SecretStr("k"))
    c = llm.get_client()
    assert isinstance(c, llm.AnthropicClient) and c.model_version == "anthropic/m1"
    assert vision.get_judge() is not None
    monkeypatch.setattr(settings, "llm_provider", "nope")
    with pytest.raises(llm.LlmError):
        llm.get_client()
