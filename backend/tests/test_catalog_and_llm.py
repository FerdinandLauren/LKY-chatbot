"""Tests for free-model discovery, validation and the fallback chain."""

from __future__ import annotations

import httpx
import pytest

from app.catalog import (
    _parse_catalog,
    discover_models,
    is_free_model_id,
    resolve_model,
)
from app.config import Settings
from app.llm import LLMClient, LLMError


def _settings(**overrides) -> Settings:
    defaults = dict(
        llm_provider="openai",
        llm_base_url="http://localhost:20128/v1",
        llm_api_key="test-key",
        llm_model="oc/deepseek-v4.1-flash-free",
        llm_models="oc/hy4-flash-free, oc/iceman-free",
        llm_api_key_optional=False,
    )
    defaults.update(overrides)
    return Settings(**defaults)


# -- model namespace -------------------------------------------------------
def test_only_opencode_free_namespace_is_free():
    assert is_free_model_id("oc/big-pickle")
    assert is_free_model_id("oc/deepseek-v4.1-flash-free")
    assert not is_free_model_id("openai/gpt-5.5")
    assert not is_free_model_id("ocz/deepseek-v4-flash-free")


def test_resolve_model_accepts_free_and_rejects_paid():
    settings = _settings()
    assert resolve_model(settings, None) is None
    assert resolve_model(settings, "  oc/big-pickle ") == "oc/big-pickle"
    with pytest.raises(ValueError, match="free namespace"):
        resolve_model(settings, "openai/gpt-5.5")


def test_model_chain_is_deduplicated():
    settings = _settings(llm_model="oc/big-pickle", llm_models="oc/big-pickle, oc/hy4-flash-free")
    assert settings.llm_model_chain == ["oc/big-pickle", "oc/hy4-flash-free"]


def test_optional_key_enables_provider():
    assert not _settings(llm_api_key="").llm_enabled
    assert _settings(llm_api_key="", llm_api_key_optional=True).llm_enabled


# -- discovery -------------------------------------------------------------
def test_catalog_filters_out_paid_models():
    payload = {
        "data": [
            {
                "id": "oc/deepseek-v4.1-flash-free",
                "capabilities": {"contextWindow": 131072, "maxOutput": 8192, "tools": True},
            },
            {"id": "openai/gpt-5.5"},
            {"id": "anthropic/claude-sonnet-4"},
            {"id": "oc/hy4-flash-free"},
        ]
    }
    catalog = _parse_catalog(payload, _settings())
    assert [model.id for model in catalog.models] == [
        "oc/deepseek-v4.1-flash-free",
        "oc/hy4-flash-free",
    ]
    assert catalog.models[0].context_window == 131072
    assert catalog.models[0].max_output_tokens == 8192
    assert catalog.models[0].tools is True
    assert catalog.source == "provider"


def test_catalog_falls_back_to_configured_when_no_free_models():
    catalog = _parse_catalog({"data": [{"id": "openai/gpt-5.5"}]}, _settings())
    assert catalog.source == "configured"
    assert [model.id for model in catalog.models] == [
        "oc/deepseek-v4.1-flash-free",
        "oc/hy4-flash-free",
        "oc/iceman-free",
    ]
    assert catalog.error


def test_discovery_falls_back_when_gateway_is_down(monkeypatch):
    class _FailingClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, *args, **kwargs):
            raise httpx.ConnectError("connection refused")

    monkeypatch.setattr("app.catalog.httpx.Client", _FailingClient)
    catalog = discover_models(_settings(), use_cache=False)
    assert catalog.source == "configured"
    assert catalog.models[0].id == "oc/deepseek-v4.1-flash-free"
    assert "ConnectError" in (catalog.error or "")


def test_discovery_returns_provider_models(monkeypatch):
    class _Client:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, headers):
            assert url.endswith("/models")
            assert headers["Authorization"] == "Bearer test-key"
            return httpx.Response(
                200,
                json={"data": [{"id": "oc/big-pickle"}, {"id": "openai/gpt-5.5"}]},
                request=httpx.Request("GET", url),
            )

    monkeypatch.setattr("app.catalog.httpx.Client", _Client)
    catalog = discover_models(_settings(), use_cache=False)
    assert catalog.source == "provider"
    assert [model.id for model in catalog.models] == ["oc/big-pickle"]


# -- fallback chain --------------------------------------------------------
def test_llm_falls_back_to_next_free_model(monkeypatch):
    calls: list[str] = []

    def fake_post(self, url, payload, headers):
        calls.append(payload["model"])
        if payload["model"] == "oc/deepseek-v4.1-flash-free":
            raise LLMError(
                "LLM returned 400: model is unavailable", status_code=400
            )
        return {"choices": [{"message": {"content": "answer"}}]}

    monkeypatch.setattr(LLMClient, "_post", fake_post)
    result = LLMClient(_settings()).complete("system", "user")
    assert result.text == "answer"
    assert result.model == "oc/hy4-flash-free"
    # The first model is attempted twice: once with response_format and once
    # without, because not every OpenAI-compatible gateway supports it.
    assert calls == [
        "oc/deepseek-v4.1-flash-free",
        "oc/deepseek-v4.1-flash-free",
        "oc/hy4-flash-free",
    ]


def test_llm_does_not_fallback_on_bad_request(monkeypatch):
    calls: list[str] = []

    def fake_post(self, url, payload, headers):
        calls.append(payload["model"])
        raise LLMError("LLM returned 401: invalid key", status_code=401)

    monkeypatch.setattr(LLMClient, "_post", fake_post)
    with pytest.raises(LLMError):
        LLMClient(_settings()).complete("system", "user")
    assert calls == ["oc/deepseek-v4.1-flash-free"]


def test_explicit_model_overrides_configured_chain(monkeypatch):
    calls: list[str] = []

    def fake_post(self, url, payload, headers):
        calls.append(payload["model"])
        return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setattr(LLMClient, "_post", fake_post)
    result = LLMClient(_settings()).complete("system", "user", model="oc/big-pickle")
    assert result.model == "oc/big-pickle"
    assert calls == ["oc/big-pickle"]
