"""FastAPI application.

The app is assembled from the pipeline modules so that each one stays testable on
its own: ``store`` holds vectors, ``retrieval`` ranks, ``generation`` answers and
verifies. This file only wires them together and exposes the HTTP surface.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .catalog import discover_models, resolve_model
from .config import get_settings
from .corpus import load_corpus
from .embeddings import Embedder
from .generation import AnswerEngine
from .llm import LLMClient
from .models import AnswerResponse, ChatRequest, HealthResponse, ModelCatalog
from .retrieval import Retriever
from .store import Store, create_store


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    return Embedder(get_settings().embedding_model)


@lru_cache(maxsize=1)
def get_store() -> Store:
    return create_store(get_settings())


@lru_cache(maxsize=1)
def get_engine() -> AnswerEngine:
    settings = get_settings()
    return AnswerEngine(
        settings,
        Retriever(settings, get_store(), get_embedder()),
        LLMClient(settings),
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Warm the model and collection so the first question is not slow.
    settings = get_settings()
    store = get_store()
    if store.count() > 0:
        get_embedder()._ensure_model()
    yield


app = FastAPI(
    title="The LKY Perspective",
    description="Evidence-grounded question answering over documented Lee Kuan Yew sources.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    settings = get_settings()
    store = get_store()
    chunks = store.count()
    docs = load_corpus(settings.corpus_dir)
    return HealthResponse(
        status="ok" if chunks > 0 else "degraded",
        documents=len(docs),
        chunks=chunks,
        embedding_model=settings.embedding_model,
        llm_mode=settings.llm_provider if settings.llm_enabled else "extractive",
        index_ready=chunks > 0,
    )


@app.get("/api/models", response_model=ModelCatalog)
def models() -> ModelCatalog:
    """Free models the configured provider currently offers.

    Discovery failure is not an error: the configured chain is returned with a
    diagnostic so the UI can still offer a working model.
    """
    return discover_models(get_settings())


@app.post("/api/chat", response_model=AnswerResponse)
def chat(request: ChatRequest) -> AnswerResponse:
    if get_store().count() == 0:
        raise HTTPException(
            status_code=503,
            detail="The knowledge base is empty. Run `python -m app.cli ingest` in the backend directory.",
        )
    try:
        model = resolve_model(get_settings(), request.model)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        return get_engine().answer(
            request.question.strip(),
            history=request.history,
            top_k=request.top_k,
            model=model,
        )
    except Exception as exc:  # pragma: no cover - defensive boundary
        raise HTTPException(status_code=500, detail=f"Answer generation failed: {exc}") from exc
