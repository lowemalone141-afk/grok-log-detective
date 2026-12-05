import httpx
import pytest

from log_detective.grok import GrokClient, GrokError, extract_code_block, extract_json


def test_requires_api_key(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    with pytest.raises(GrokError):
        GrokClient()


def test_chat_sends_openai_compatible_request(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key")
    monkeypatch.setenv("GROK_MODEL", "grok-test")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = request.read().decode()
        return httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})

    client = GrokClient(transport=httpx.MockTransport(handler))
    assert client.chat([{"role": "user", "content": "x"}]) == "hi"
    assert seen["url"] == "https://api.x.ai/v1/chat/completions"
    assert seen["auth"] == "Bearer test-key"
    assert '"grok-test"' in seen["body"]


def test_chat_raises_on_http_error(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "k")
    client = GrokClient(transport=httpx.MockTransport(lambda r: httpx.Response(401, text="bad key")))
    with pytest.raises(GrokError, match="401"):
        client.chat([{"role": "user", "content": "x"}])


def test_extract_helpers():
    assert extract_json('Sure!\n```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('prefix {"b": [1, 2]} suffix') == {"b": [1, 2]}
    assert extract_code_block("```python\nprint(1)\n```", "python") == "print(1)"
    with pytest.raises(GrokError):
        extract_json("no json here")
