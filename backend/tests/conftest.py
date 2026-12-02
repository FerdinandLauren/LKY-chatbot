"""Shared fixtures: document and retrieval factories, plus a temp store."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.chunking import Chunk
from app.config import Settings
from app.corpus import SourceDoc
from app.retrieval import Retrieved


@pytest.fixture
def make_doc():
    def _make(text: str, doc_id: str = "doc-a", **overrides) -> SourceDoc:
        defaults = dict(
            title="Test speech",
            date="2005-04-28",
            venue="Kuala Lumpur",
            publisher="Ministry of Information",
            source_type="speech",
            url="https://example.org/record",
            license_note="Public record.",
            raw_file="raw.htm",
            topic=["governance"],
        )
        defaults.update(overrides)
        return SourceDoc(doc_id=doc_id, text=text, **defaults)

    return _make


@pytest.fixture
def make_chunk():
    def _make(
        text: str,
        chunk_id: str = "doc-a:000",
        doc_id: str = "doc-a",
        chunk_index: int = 0,
    ) -> Chunk:
        return Chunk(
            id=chunk_id,
            doc_id=doc_id,
            chunk_index=chunk_index,
            text=text,
            title="Test speech",
            date="2005-04-28",
            venue="Kuala Lumpur",
            publisher="Ministry of Information",
            source_type="speech",
            url="https://example.org/record",
            license_note="Public record.",
            topic=["governance"],
        )

    return _make


@pytest.fixture
def make_hit():
    def _make(text: str, doc_id: str = "doc-a", similarity: float = 0.9) -> Retrieved:
        metadata = {
            "doc_id": doc_id,
            "chunk_index": 0,
            "title": "Test speech",
            "date": "2005-04-28",
            "year": 2005,
            "venue": "Kuala Lumpur",
            "publisher": "Ministry of Information",
            "source_type": "speech",
            "url": "https://example.org/record",
            "license_note": "Public record.",
            "topic": "governance",
        }
        return Retrieved(
            id=f"{doc_id}:000",
            text=text,
            metadata=metadata,
            similarity=similarity,
            lexical=0.0,
            score=similarity,
        )

    return _make


@pytest.fixture
def temp_settings(tmp_path: Path) -> Settings:
    """Settings pointing at a throwaway directory, NumPy backend, no LLM."""
    return Settings(
        vector_backend="numpy",
        chroma_dir=tmp_path / "chroma",
        corpus_dir=tmp_path / "corpus",
        llm_provider="none",
        llm_api_key="",
    )
