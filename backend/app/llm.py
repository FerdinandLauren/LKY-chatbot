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

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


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

    def complete(self, system: str, user: str, model: str | None = None) -> LLMResult:
        """Generate one completion, trying the configured fallback chain.

        ``model`` is a per-request choice (already validated against the free
        namespace). When omitted, the chain is LKY_LLM_MODEL followed by
        LKY_LLM_MODELS. A model is only skipped for failures that another model
        could plausibly fix: not-found/unavailable, rate limits, timeouts and
        5xx responses. Authentication and malformed-request errors are raised
        immediately.
        """
        if not self.enabled:
            raise LLMError("no LLM configured")

        chain = [model] if model else self.settings.llm_model_chain
        last: LLMError | None = None
        for index, candidate in enumerate(chain):
            try:
                return self._complete_with(candidate, system, user)
            except LLMError as exc:
                last = exc
                if index == len(chain) - 1 or not self._may_try_next(exc):
                    raise
        raise last or LLMError("no model configured")

    def _complete_with(self, model: str, system: str, user: str) -> LLMResult:
        if self.settings.llm_provider == "anthropic":
            return self._anthropic(model, system, user)
        return self._openai(model, system, user)

    @staticmethod
    def _may_try_next(exc: LLMError) -> bool:
        status = exc.status_code
        if status is not None:
            if status in {404, 408, 409, 425, 429} or status >= 500:
                return True
            if status in {400, 422} and "model" in str(exc).lower():
                return True
            return False
        message = str(exc).lower()
        return "timed out" in message or "timeout" in message or "connection" in message

    # -- wire formats ------------------------------------------------------
    def _openai(self, model: str, system: str, user: str) -> LLMResult:
        url = self.settings.llm_base_url.rstrip("/") + "/chat/completions"
        base_payload = {
            "model": model,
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
        return LLMResult(text=text or "", provider="openai", model=model)

    def _anthropic(self, model: str, system: str, user: str) -> LLMResult:
        url = self.settings.llm_base_url.rstrip("/") + "/v1/messages"
        payload = {
            "model": model,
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
        return LLMResult(text=text, provider="anthropic", model=model)

    def _post(self, url: str, payload: dict, headers: dict) -> dict:
        try:
            with httpx.Client(timeout=self.settings.llm_timeout_seconds) as client:
                response = client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM request failed: {exc}") from exc
        if response.status_code >= 400:
            raise LLMError(
                f"LLM returned {response.status_code}: {response.text[:400]}",
                status_code=response.status_code,
            )
        try:
            return response.json()
        except json.JSONDecodeError as exc:
            raise LLMError("LLM returned a non-JSON body") from exc
