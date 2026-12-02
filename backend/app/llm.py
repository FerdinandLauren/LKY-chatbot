"""Provider-agnostic LLM access.

Two wire formats are supported, both over plain ``httpx``:

* ``openai``    - ``POST {base_url}/chat/completions``. This covers [OI],
  Groq, Together, DeepSeek, OpenRouter, Mistral, Ollama (``/v1``), LM Studio and
  vLLM, so the deployment target is a configuration change, not a code change.
* ``anthropic`` - ``POST {base_url}/v1/messages``.

No SDK is used: the request/response surface we need is tiny, and skipping the
SDKs keeps the dependency tree auditable.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import httpx

from .config import Settings


class LLMError(RuntimeError):
    """Raised for transport failures, bad status codes and malformed payloads."""


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str


class LLMClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def enabled(self) -> bool:
        return self.settings.llm_enabled

    def complete(self, system: str, user: str) -> LLMResult:
        if not self.enabled:
            raise LLMError("no LLM configured")
        if self.settings.llm_provider == "anthropic":
            return self._anthropic(system, user)
        return self._openai(system, user)

    # -- wire formats ------------------------------------------------------
    def _openai(self, system: str, user: str) -> LLMResult:
        url = self.settings.llm_base_url.rstrip("/") + "/chat/completions"
        base_payload = {
            "model": self.settings.llm_model,
            "temperature": self.settings.llm_temperature,
            "max_tokens": self.settings.llm_max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.settings.llm_api_key}",
            "Content-Type": "application/json",
        }

        # Not every OpenAI-compatible server implements response_format; retry
        # without it rather than failing the request.
        try:
            data = self._post(url, {**base_payload, "response_format": {"type": "json_object"}}, headers)
        except LLMError as exc:
            if "response_format" not in str(exc).lower() and "400" not in str(exc):
                raise
            data = self._post(url, base_payload, headers)

        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"unexpected chat-completions payload: {data}") from exc
        return LLMResult(text=text or "", provider="openai", model=self.settings.llm_model)

    def _anthropic(self, system: str, user: str) -> LLMResult:
        url = self.settings.llm_base_url.rstrip("/") + "/v1/messages"
        payload = {
            "model": self.settings.llm_model,
            "max_tokens": self.settings.llm_max_tokens,
            "temperature": self.settings.llm_temperature,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        headers = {
            "x-api-key": self.settings.llm_api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        data = self._post(url, payload, headers)
        blocks = data.get("content") or []
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        if not text:
            raise LLMError(f"empty Anthropic response: {data}")
        return LLMResult(text=text, provider="anthropic", model=self.settings.llm_model)

    def _post(self, url: str, payload: dict, headers: dict) -> dict:
        try:
            with httpx.Client(timeout=self.settings.llm_timeout_seconds) as client:
                response = client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM request failed: {exc}") from exc
        if response.status_code >= 400:
            raise LLMError(f"LLM returned {response.status_code}: {response.text[:400]}")
        try:
            return response.json()
        except json.JSONDecodeError as exc:
            raise LLMError("LLM returned a non-JSON body") from exc
