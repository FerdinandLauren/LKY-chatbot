"""Embedding provider.

``fastembed`` runs BAAI/bge-small-en-v1.5 on CPU through ONNX Runtime, so the
project needs no PyTorch download and no embedding API key. The model is loaded
lazily and cached for the process lifetime; the same instance is used for both
documents and queries so the vector space always matches.
"""

from __future__ import annotations

import threading

import numpy as np

# bge models are trained with an instruction prefix on the query side only.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder:
    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model = None
        self._lock = threading.Lock()

    @property
    def dimension(self) -> int:
        return 384

    def _ensure_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from fastembed import TextEmbedding

                    self._model = TextEmbedding(model_name=self.model_name)
        return self._model

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        model = self._ensure_model()
        vectors = [np.asarray(v, dtype=np.float32) for v in model.embed(texts, batch_size=batch_size)]
        return [self._normalise(v) for v in vectors]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([QUERY_PREFIX + text])[0]

    @staticmethod
    def _normalise(vector: np.ndarray) -> list[float]:
        norm = float(np.linalg.norm(vector))
        if norm == 0.0:
            return vector.tolist()
        return (vector / norm).tolist()
