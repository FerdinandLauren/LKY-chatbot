"""ChromaDB persistence layer.

The store is deliberately thin: upsert chunks with precomputed vectors, then
query by vector. No embedding function is registered with Chroma, because the
pipeline owns embedding so that document and query vectors can never drift.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .chunking import Chunk
from .config import Settings

MANIFEST_KEY = "embedding_model"


class VectorStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = None
        self._collection = None

    # -- lifecycle ---------------------------------------------------------
    def _ensure(self):
        if self._collection is None:
            import chromadb
            from chromadb.config import Settings as ChromaSettings

            self.settings.chroma_dir.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=str(self.settings.chroma_dir),
                settings=ChromaSettings(anonymized_telemetry=False, allow_reset=True),
            )
            self._collection = self._client.get_or_create_collection(
                name=self.settings.collection_name,
                embedding_function=None,
                metadata={"hnsw:space": "cosine", MANIFEST_KEY: self.settings.embedding_model},
            )
        return self._collection

    def reset(self) -> None:
        collection = self._ensure()
        existing = collection.get(include=[])
        if existing["ids"]:
            collection.delete(ids=existing["ids"])

    # -- writes ------------------------------------------------------------
    def upsert(self, chunks: list[Chunk], vectors: list[list[float]]) -> int:
        if not chunks:
            return 0
        if len(chunks) != len(vectors):
            raise ValueError("chunk/vector count mismatch")
        collection = self._ensure()
        collection.upsert(
            ids=[c.id for c in chunks],
            embeddings=vectors,
            documents=[c.text for c in chunks],
            metadatas=[c.metadata() for c in chunks],
        )
        return len(chunks)

    # -- reads -------------------------------------------------------------
    def count(self) -> int:
        return self._ensure().count()

    def query(self, vector: list[float], top_k: int) -> list[dict[str, Any]]:
        collection = self._ensure()
        if collection.count() == 0:
            return []
        result = collection.query(
            query_embeddings=[vector],
            n_results=min(top_k, collection.count()),
            include=["documents", "metadatas", "distances"],
        )
        hits: list[dict[str, Any]] = []
        for chunk_id, doc, meta, distance in zip(
            result["ids"][0],
            result["documents"][0],
            result["metadatas"][0],
            result["distances"][0],
        ):
            # Cosine distance -> similarity.
            hits.append(
                {
                    "id": chunk_id,
                    "text": doc,
                    "metadata": meta,
                    "similarity": 1.0 - float(distance),
                }
            )
        return hits

    def all_texts(self) -> list[dict[str, Any]]:
        collection = self._ensure()
        payload = collection.get(include=["documents", "metadatas"])
        return [
            {"id": i, "text": d, "metadata": m}
            for i, d, m in zip(payload["ids"], payload["documents"], payload["metadatas"])
        ]

    def export_manifest(self, path: Path) -> None:
        path.write_text(
            json.dumps(
                {
                    "collection": self.settings.collection_name,
                    "embedding_model": self.settings.embedding_model,
                    "count": self.count(),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
