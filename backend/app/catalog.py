"""Provider model discovery and free-model selection.

9Router exposes every connected provider in one catalogue. Only the OpenCode
Free namespace (``oc/``) is treated as free here; every other id may route to a
paid provider and is therefore never offered or auto-selected. When discovery
is unavailable the configured chain (``LKY_LLM_MODEL`` / ``LKY_LLM_MODELS``) is
returned instead, so the application never invents a model id.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from .config import Settings
from .models import ModelCatalog, ModelInfo

FREE_MODEL_PREFIX = "oc/"
DISCOVERY_TIMEOUT_SECONDS = 6.0
_CACHE_TTL_SECONDS = 60.0

# Successful and failed lookups are cached briefly so opening the UI does not
# hammer a gateway that is down.
_cache: dict[tuple[str, str], tuple[float, ModelCatalog]] = {}


def is_free_model_id(model_id: str) -> bool:
    """True only for the OpenCode Free namespace that 9Router documents as free."""
    return model_id.strip().startswith(FREE_MODEL_PREFIX)


def configured_models(settings: Settings) -> list[ModelInfo]:
    return [
        ModelInfo(id=model, label=model)
        for model in settings.llm_model_chain
        if model
    ]


def _configured_catalog(settings: Settings, error: str | None) -> ModelCatalog:
    models = configured_models(settings)
    return ModelCatalog(
        models=models,
        default=models[0].id if models else None,
        source="configured",
        error=error,
    )


def _model_from_entry(entry: dict[str, Any]) -> ModelInfo | None:
    model_id = entry.get("id")
    if not isinstance(model_id, str) or not is_free_model_id(model_id):
        return None

    capabilities = entry.get("capabilities")
    caps = capabilities if isinstance(capabilities, dict) else {}
    context_window = caps.get("contextWindow")
    if not isinstance(context_window, int) or context_window <= 0:
        context_window = entry.get("context_window")
    max_output = caps.get("maxOutput")
    if not isinstance(max_output, int) or max_output <= 0:
        max_output = entry.get("max_completion_tokens")

    return ModelInfo(
        id=model_id,
        label=model_id,
        context_window=context_window if isinstance(context_window, int) else None,
        max_output_tokens=max_output if isinstance(max_output, int) else None,
        vision=bool(caps.get("vision")),
        tools=bool(caps.get("tools")),
        reasoning=bool(caps.get("reasoning")),
    )


def _parse_catalog(payload: Any, settings: Settings) -> ModelCatalog:
    entries = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(entries, list):
        return _configured_catalog(settings, "The provider returned an unrecognised model list.")

    models: list[ModelInfo] = []
    seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        model = _model_from_entry(entry)
        if model is None or model.id in seen:
            continue
        seen.add(model.id)
        models.append(model)

    if not models:
        return _configured_catalog(
            settings,
            "The provider reported no free models; using the configured model list.",
        )

    configured = settings.llm_model
    default = configured if configured in seen else models[0].id
    return ModelCatalog(models=models, default=default, source="provider", error=None)


def discover_models(settings: Settings, *, use_cache: bool = True) -> ModelCatalog:
    """Return the free models the configured provider currently exposes.

    Discovery is only attempted for an OpenAI-compatible provider. Any failure
    degrades to the configured chain rather than raising, because the chat
    endpoint must keep working even when the catalogue endpoint does not.
    """
    if not settings.llm_enabled or settings.llm_provider != "openai":
        return _configured_catalog(
            settings,
            "Model discovery needs an OpenAI-compatible provider; using the configured list.",
        )

    cache_key = (settings.llm_base_url, settings.llm_api_key)
    now = time.monotonic()
    if use_cache:
        cached = _cache.get(cache_key)
        if cached and now - cached[0] < _CACHE_TTL_SECONDS:
            return cached[1]

    headers = {"Accept": "application/json"}
    if settings.llm_api_key:
        headers["Authorization"] = f"Bearer {settings.llm_api_key}"

    try:
        with httpx.Client(timeout=DISCOVERY_TIMEOUT_SECONDS) as client:
            response = client.get(
                settings.llm_base_url.rstrip("/") + "/models", headers=headers
            )
        if response.status_code >= 400:
            catalog = _configured_catalog(
                settings,
                f"The provider returned HTTP {response.status_code} for its model list.",
            )
        else:
            catalog = _parse_catalog(response.json(), settings)
    except (httpx.HTTPError, ValueError) as exc:
        catalog = _configured_catalog(
            settings, f"Model discovery failed: {type(exc).__name__}: {str(exc)[:200]}"
        )

    if use_cache:
        _cache[cache_key] = (now, catalog)
    return catalog


def resolve_model(settings: Settings, requested: str | None) -> str | None:
    """Validate a per-request model choice.

    Only ids in the free namespace are accepted, so a caller cannot point the
    application at a paid model by editing the request body. ``None`` keeps the
    configured chain.
    """
    if requested is None:
        return None
    model = requested.strip()
    if not model:
        return None
    if not is_free_model_id(model):
        raise ValueError(
            f"Model '{model}' is not in the free namespace ({FREE_MODEL_PREFIX}); "
            "configure it explicitly with LKY_LLM_MODEL to use it."
        )
    return model
