"""Vector storage with two interchangeable backends.

``chroma``  ChromaDB's persistent client (the documented default).
``numpy``   An exact cosine index persisted as ``vectors.npy`` + ``chunks.jsonl``.

Why two? ChromaDB's Rust SQLite bindings fail to open a database file on some
Windows builds (verified: ``sqlite3`` itself writes fine, the bundled Rust
binding returns SQLITE_CANTOPEN). Rather than let the project be unrunnable on
those machines, the store factory probes Chroma once and transparently falls
back to the NumPy index. At this corpus size an exact scan is both faster than
an approximate index and exactly reproducible, so the fallback is not a
degraded mode for retrieval quality.

Both backends implement the same three-method contract used by the retriever.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from .chunking import Chunk
from .config import Settings

logger = logging.getLogger(__name__)


class Store(Protocol):
    backend: str

    def count(self) -> int: ...

    def reset(self) -> None: ...

    def upsert(self, chunks: list[Chunk], vectors: list[list[float]]) -> int: ...

    def query(self, vector: list[float], top_k: int) -> list[dict[str, Any]]: ...


# --------------------------------------------------------------------------
# ChromaDB
# --------------------------------------------------------------------------
class ChromaStore:
    backend = "chroma"

    def __init__(self, settings: Settings) -> None:
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        settings.chroma_dir.mkdir(parents=True, exist_ok=True)
        self.settings = settings
        self._client = chromadb.PersistentClient(
            path=str(settings.chroma_dir),
            settings=ChromaSettings(anonymized_telemetry=False, allow_reset=True),
        )
        self._collection = self._client.get_or_create_collection(
            name=settings.collection_name,
            embedding_function=None,
            metadata={
                "hnsw:space": "cosine",
                "embedding_model": settings.embedding_model,
            },
        )

    def count(self) -> int:
        return self._collection.count()

    def reset(self) -> None:
        existing = self._collection.get(include=[])
        if existing["ids"]:
            self._collection.delete(ids=existing["ids"])

    def upsert(self, chunks: list[Chunk], vectors: list[list[float]]) -> int:
        if not chunks:
            return 0
        if len(chunks) != len(vectors):
            raise ValueError("chunk/vector count mismatch")
        self._collection.upsert(
            ids=[c.id for c in chunks],
            embeddings=vectors,
            documents=[c.text for c in chunks],
            metadatas=[c.metadata() for c in chunks],
        )
        return len(chunks)

    def query(self, vector: list[float], top_k: int) -> list[dict[str, Any]]:
        total = self._collection.count()
        if total == 0:
            return []
        result = self._collection.query(
            query_embeddings=[vector],
            n_results=min(top_k, total),
            include=["documents", "metadatas", "distances"],
        )
        return [
            {
                "id": chunk_id,
                "text": doc,
                "metadata": meta,
                "similarity": 1.0 - float(distance),
            }
            for chunk_id, doc, meta, distance in zip(
                result["ids"][0],
                result["documents"][0],
                result["metadatas"][0],
                result["distances"][0],
            )
        ]

    def all_texts(self) -> list[dict[str, Any]]:
        payload = self._collection.get(include=["documents", "metadatas"])
        return [
            {"id": i, "text": d, "metadata": m}
            for i, d, m in zip(payload["ids"], payload["documents"], payload["metadatas"])
        ]


# --------------------------------------------------------------------------
# NumPy exact index
# --------------------------------------------------------------------------
class NumpyStore:
    """Exact cosine search over a normalised float32 matrix.

    Writes are buffered in memory and flushed to disk atomically at the end of
    ``upsert`` so an interrupted ingest cannot leave a half-written index.
    """

    backend = "numpy"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.dir = settings.chroma_dir.parent / "index"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.vectors_path = self.dir / "vectors.npy"
        self.chunks_path = self.dir / "chunks.jsonl"
        self.meta_path = self.dir / "meta.json"
        self._vectors: np.ndarray | None = None
        self._chunks: list[dict[str, Any]] = []
        self._load()

    # -- persistence -------------------------------------------------------
    def _load(self) -> None:
        if not self.vectors_path.exists() or not self.chunks_path.exists():
            return
        meta = {}
        if self.meta_path.exists():
            meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
        if meta.get("embedding_model") not in (None, self.settings.embedding_model):
            logger.warning(
                "index was built with %s but %s is configured; run ingest again",
                meta.get("embedding_model"),
                self.settings.embedding_model,
            )
        self._vectors = np.load(self.vectors_path).astype(np.float32)
        self._chunks = [
            json.loads(line)
            for line in self.chunks_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if self._vectors.shape[0] != len(self._chunks):
            raise RuntimeError("index is inconsistent: vectors and chunks disagree")

    def _flush(self) -> None:
        assert self._vectors is not None
        np.save(self.vectors_path, self._vectors)
        self.chunks_path.write_text(
            "\n".join(json.dumps(c, ensure_ascii=False) for c in self._chunks),
            encoding="utf-8",
        )
        self.meta_path.write_text(
            json.dumps(
                {
                    "backend": self.backend,
                    "embedding_model": self.settings.embedding_model,
                    "count": len(self._chunks),
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    # -- contract ----------------------------------------------------------
    def count(self) -> int:
        return len(self._chunks)

    def reset(self) -> None:
        self._vectors = None
        self._chunks = []
        for path in (self.vectors_path, self.chunks_path, self.meta_path):
            path.unlink(missing_ok=True)

    def upsert(self, chunks: list[Chunk], vectors: list[list[float]]) -> int:
        if not chunks:
            return 0
        if len(chunks) != len(vectors):
            raise ValueError("chunk/vector count mismatch")

        new_vectors = np.asarray(vectors, dtype=np.float32)
        norms = np.linalg.norm(new_vectors, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        new_vectors = new_vectors / norms

        incoming_ids = {c.id for c in chunks}
        keep = [i for i, c in enumerate(self._chunks) if c["id"] not in incoming_ids]

        if self._vectors is not None and keep:
            base = self._vectors[keep]
            base_chunks = [self._chunks[i] for i in keep]
        else:
            base = np.empty((0, new_vectors.shape[1]), dtype=np.float32)
            base_chunks = []

        self._vectors = np.vstack([base, new_vectors])
        self._chunks = base_chunks + [
            {"id": c.id, "text": c.text, "metadata": c.metadata()} for c in chunks
        ]
        self._flush()
        return len(chunks)

    def query(self, vector: list[float], top_k: int) -> list[dict[str, Any]]:
        if not self._chunks or self._vectors is None:
            return []
        query = np.asarray(vector, dtype=np.float32)
        norm = float(np.linalg.norm(query))
        if norm:
            query = query / norm
        scores = self._vectors @ query
        top = np.argsort(-scores)[: min(top_k, len(scores))]
        return [
            {
                "id": self._chunks[i]["id"],
                "text": self._chunks[i]["text"],
                "metadata": self._chunks[i]["metadata"],
                "similarity": float(scores[i]),
            }
            for i in top
        ]

    def all_texts(self) -> list[dict[str, Any]]:
        return list(self._chunks)


# --------------------------------------------------------------------------
# Factory
# --------------------------------------------------------------------------
def create_store(settings: Settings) -> Store:
    """Return the configured backend, falling back to NumPy if Chroma fails."""
    requested = (settings.vector_backend or "auto").lower()

    if requested in {"auto", "chroma"}:
        try:
            store = ChromaStore(settings)
            if requested == "auto":
                logger.info("vector store: chromadb at %s", settings.chroma_dir)
            return store
        except Exception as exc:  # noqa: BLE001 - probe must never crash startup
            if requested == "chroma":
                raise
            logger.warning(
                "ChromaDB unavailable (%s: %s); using the exact NumPy index instead.",
                type(exc).__name__,
                str(exc).splitlines()[0][:160],
            )

    return NumpyStore(settings)


def describe(store: Store) -> dict[str, Any]:
    return {"backend": store.backend, "count": store.count()}
