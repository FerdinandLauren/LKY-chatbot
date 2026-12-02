"""Embedding provider.

``fastembed`` runs BAAI/bge-small-en-v1.5 on CPU through ONNX Runtime, so the
project needs no PyTorch download and no embedding API key. The model is loaded
lazily and cached for the process lifetime; the same instance is used for both
documents and queries so the vector space always matches.

On some Windows machines Hugging Face's Xet transfer backend fails with
``Access is denied``. We therefore download the small ONNX bundle ourselves with
Xet disabled and hand fastembed a local path. This is a transport workaround, not
a change of model.
"""

from __future__ import annotations

import logging
import os
import threading
from pathlib import Path

import numpy as np

from .config import DATA_DIR

# Hugging Face's Xet transfer backend fails with "Access is denied" on some
# Windows setups. These must be set before huggingface_hub is imported, which is
# why they live at module scope rather than inside the download function.
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_ENABLE_HF_TRANSFER", "0")

# bge models are trained with an instruction prefix on the query side only.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

# Files fastembed needs next to the optimised ONNX graph.
MODEL_FILES = (
    "model_optimized.onnx",
    "tokenizer.json",
    "config.json",
    "special_tokens_map.json",
    "tokenizer_config.json",
    "vocab.txt",
    "ort_config.json",
)

logger = logging.getLogger(__name__)


def _hf_repo_for(model_name: str) -> str:
    """Resolve the ONNX repository fastembed would have used for this model."""
    from fastembed import TextEmbedding

    for entry in TextEmbedding.list_supported_models():
        if entry.get("model") == model_name:
            sources = entry.get("sources") or {}
            repo = sources.get("hf") if isinstance(sources, dict) else None
            if repo:
                return repo
    return model_name


class Embedder:
    def __init__(self, model_name: str, cache_dir: Path | None = None) -> None:
        self.model_name = model_name
        self.cache_dir = cache_dir or (DATA_DIR / "models")
        self._model = None
        self._lock = threading.Lock()

    @property
    def dimension(self) -> int:
        return 384

    # -- model loading -----------------------------------------------------
    def _local_dir(self) -> Path | None:
        if not self.cache_dir:
            return None
        candidate = self.cache_dir / self.model_name.replace("/", "--")
        return candidate if (candidate / "model_optimized.onnx").exists() else None

    def _download(self) -> Path:
        """Fetch the ONNX bundle into ``cache_dir`` with Xet disabled."""
        assert self.cache_dir is not None
        from huggingface_hub import snapshot_download

        target = self.cache_dir / self.model_name.replace("/", "--")
        target.mkdir(parents=True, exist_ok=True)
        snapshot_download(
            repo_id=_hf_repo_for(self.model_name),
            allow_patterns=list(MODEL_FILES),
            local_dir=str(target),
        )
        return target

    def _ensure_model(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model

            from fastembed import TextEmbedding

            local = self._local_dir()
            if local:
                logger.info("embedding model: %s (local %s)", self.model_name, local)
                self._model = TextEmbedding(
                    model_name=self.model_name,
                    specific_model_path=str(local),
                )
                return self._model

            try:
                logger.info("embedding model: %s (fastembed download)", self.model_name)
                self._model = TextEmbedding(model_name=self.model_name)
            except Exception as exc:  # noqa: BLE001 - transport fallback
                if self.cache_dir is None:
                    raise
                logger.warning(
                    "fastembed download failed (%s); retrying via huggingface_hub.",
                    type(exc).__name__,
                )
                local = self._download()
                self._model = TextEmbedding(
                    model_name=self.model_name,
                    specific_model_path=str(local),
                )
        return self._model

    # -- public API --------------------------------------------------------
    def embed_documents(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        model = self._ensure_model()
        vectors = [
            np.asarray(v, dtype=np.float32)
            for v in model.embed(texts, batch_size=batch_size)
        ]
        return [self._normalise(v) for v in vectors]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([QUERY_PREFIX + text])[0]

    @staticmethod
    def _normalise(vector: np.ndarray) -> list[float]:
        norm = float(np.linalg.norm(vector))
        if norm == 0.0:
            return vector.tolist()
        return (vector / norm).tolist()
