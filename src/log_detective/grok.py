"""Minimal client for the xAI Grok API (OpenAI-compatible chat completions)."""
from __future__ import annotations

import json
import os
import re
from typing import Any, Protocol

import httpx

DEFAULT_BASE_URL = "https://api.x.ai/v1"
DEFAULT_MODEL = "grok-4"


class GrokError(RuntimeError):
    """Raised when the Grok API is misconfigured or returns an error."""


class ChatClient(Protocol):
    def chat(self, messages: list[dict[str, str]], temperature: float = 0.2) -> str: ...


class GrokClient:
    """Tiny synchronous client. The API key is read from ``XAI_API_KEY`` only."""

    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        timeout: float = 120.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        api_key = os.environ.get("XAI_API_KEY")
        if not api_key:
            raise GrokError("XAI_API_KEY is not set. Get a key at https://console.x.ai and export it.")
        self._api_key = api_key
        self.model = model or os.environ.get("GROK_MODEL") or DEFAULT_MODEL
        self.base_url = (base_url or os.environ.get("XAI_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self._http = httpx.Client(timeout=timeout, transport=transport)

    def chat(self, messages: list[dict[str, str]], temperature: float = 0.2) -> str:
        try:
            resp = self._http.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self.model, "messages": messages, "temperature": temperature},
            )
        except httpx.HTTPError as exc:
            raise GrokError(f"Could not reach the xAI API: {exc}") from exc
        if resp.status_code >= 400:
            raise GrokError(f"xAI API error {resp.status_code}: {resp.text[:300]}")
        try:
            return resp.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError) as exc:
            raise GrokError("Unexpected response from the xAI API") from exc


_FENCE = re.compile(r"```(?:[a-zA-Z0-9_+-]*)\s*\n(.*?)```", re.DOTALL)


def extract_code_block(text: str, lang: str | None = None) -> str:
    """Return the first fenced code block (optionally of a given language), else the text."""
    if lang:
        m = re.search(r"```" + re.escape(lang) + r"\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
        if m:
            return m.group(1).strip("\n")
    m = _FENCE.search(text)
    return (m.group(1) if m else text).strip("\n")


def extract_json(text: str) -> Any:
    """Parse JSON from a model reply, tolerating code fences and surrounding prose."""
    candidates = [m.group(1) for m in _FENCE.finditer(text)] + [text]
    for cand in candidates:
        cand = cand.strip()
        try:
            return json.loads(cand)
        except ValueError:
            pass
        for opener, closer in (("{", "}"), ("[", "]")):
            start, end = cand.find(opener), cand.rfind(closer)
            if start != -1 and end > start:
                try:
                    return json.loads(cand[start : end + 1])
                except ValueError:
                    continue
    raise GrokError("Model reply did not contain valid JSON")
