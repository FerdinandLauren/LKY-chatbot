"""Tests for retrieval diversity, the NumPy store, and the API surface."""

from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.retrieval import Retriever, tokenise
from app.store import NumpyStore, create_store


# -- retrieval helpers -----------------------------------------------------
class _StubEmbedder:
    """Deterministic embedder: maps text to a fixed small vector space."""

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0]


def _ranked(make_hit, specs):
    return [make_hit("text", doc_id=doc, similarity=sim) for doc, sim in specs]


def test_diversify_caps_two_per_document(make_hit, temp_settings):
    retriever = Retriever(temp_settings, store=None, embedder=_StubEmbedder())  # type: ignore[arg-type]
    ranked = _ranked(
        make_hit,
        [("a", 0.9), ("a", 0.8), ("a", 0.7), ("b", 0.6), ("b", 0.5), ("c", 0.4)],
    )
    chosen = retriever._diversify(ranked, k=4)
    assert [h.metadata["doc_id"] for h in chosen] == ["a", "a", "b", "b"]


def test_diversify_backfills_when_documents_run_out(make_hit, temp_settings):
    retriever = Retriever(temp_settings, store=None, embedder=_StubEmbedder())  # type: ignore[arg-type]
    ranked = _ranked(make_hit, [("a", 0.9), ("a", 0.8), ("a", 0.7), ("a", 0.6)])
    chosen = retriever._diversify(ranked, k=4)
    assert len(chosen) == 4


def test_tokenise_drops_stopwords_and_short_tokens():
    terms = tokenise("What did Lee Kuan Yew say about the integrity of government?")
    assert "integrity" in terms
    assert "government" in terms
    assert "the" not in terms
    assert "did" not in terms


def test_is_supported_respects_floor(make_hit, temp_settings):
    settings = Settings(min_relevance=0.5, llm_provider="none", llm_api_key="")
    retriever = Retriever(settings, store=None, embedder=_StubEmbedder())  # type: ignore[arg-type]
    assert retriever.is_supported([make_hit("t", similarity=0.6)])
    assert not retriever.is_supported([make_hit("t", similarity=0.4)])


# -- NumPy store -----------------------------------------------------------
def test_store_roundtrip_and_ordering(make_chunk, temp_settings):
    store = NumpyStore(temp_settings)
    chunks = [
        make_chunk("alpha", "d:000"),
        make_chunk("beta", "d:001", chunk_index=1),
        make_chunk("gamma", "d:002", chunk_index=2),
    ]
    vectors = [[1.0, 0.0], [0.7071, 0.7071], [0.0, 1.0]]
    assert store.upsert(chunks, vectors) == 3
    assert store.count() == 3

    hits = store.query([1.0, 0.0], top_k=3)
    assert [h["id"] for h in hits] == ["d:000", "d:001", "d:002"]
    assert hits[0]["similarity"] == pytest.approx(1.0, abs=1e-5)
    assert hits[1]["similarity"] == pytest.approx(0.7071, abs=1e-3)


def test_store_persists_across_instances(make_chunk, temp_settings):
    first = NumpyStore(temp_settings)
    first.upsert([make_chunk("alpha", "d:000")], [[1.0, 0.0]])
    second = NumpyStore(temp_settings)
    assert second.count() == 1
    assert second.query([1.0, 0.0], top_k=1)[0]["text"] == "alpha"


def test_store_upsert_same_id_replaces(make_chunk, temp_settings):
    store = NumpyStore(temp_settings)
    store.upsert([make_chunk("old", "d:000")], [[1.0, 0.0]])
    store.upsert([make_chunk("new", "d:000")], [[1.0, 0.0]])
    assert store.count() == 1
    assert store.query([1.0, 0.0], top_k=1)[0]["text"] == "new"


def test_store_reset_clears_everything(make_chunk, temp_settings):
    store = NumpyStore(temp_settings)
    store.upsert([make_chunk("alpha", "d:000")], [[1.0, 0.0]])
    store.reset()
    assert store.count() == 0
    assert store.query([1.0, 0.0], top_k=1) == []


def test_store_query_on_empty_index_is_safe(temp_settings):
    assert NumpyStore(temp_settings).query([1.0, 0.0], top_k=3) == []


def test_create_store_honours_numpy_backend(temp_settings):
    assert create_store(temp_settings).backend == "numpy"


def test_numpy_vectors_are_normalised(make_chunk, temp_settings):
    store = NumpyStore(temp_settings)
    store.upsert([make_chunk("alpha", "d:000")], [[3.0, 4.0]])
    norms = np.linalg.norm(store._vectors, axis=1)  # noqa: SLF001 - deliberate
    assert norms[0] == pytest.approx(1.0)


# -- API -------------------------------------------------------------------
@pytest.fixture
def client(monkeypatch):
    from app import main

    class _EmptyStore:
        backend = "numpy"

        def count(self) -> int:
            return 0

        def query(self, vector, top_k):  # noqa: ANN001, ARG002
            return []

    monkeypatch.setattr(main, "get_store", lambda: _EmptyStore())
    return TestClient(main.app)


def test_health_reports_degraded_without_index(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["index_ready"] is False
    assert body["status"] == "degraded"
    assert body["chunks"] == 0


def test_chat_returns_503_when_index_empty(client):
    response = client.post("/api/chat", json={"question": "Why integrity?"})
    assert response.status_code == 503
    assert "empty" in response.json()["detail"].lower()


def test_chat_rejects_empty_question(client):
    response = client.post("/api/chat", json={"question": ""})
    assert response.status_code == 422
