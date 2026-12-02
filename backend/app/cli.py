"""Command line entry points.

    python -m app.cli build-corpus   # raw HTML/PDF -> clean text
    python -m app.cli ingest         # build-corpus + chunk + embed + index
    python -m app.cli status         # what is in the index
    python -m app.cli ask "..."      # one question, printed to the terminal
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .chunking import chunk_corpus
from .config import DATA_DIR, get_settings
from .corpus import build_corpus, load_corpus
from .embeddings import Embedder
from .generation import AnswerEngine
from .llm import LLMClient
from .retrieval import Retriever
from .store import create_store

MANIFEST = DATA_DIR / "sources.json"
RAW_DIR = DATA_DIR / "raw"


def build_corpus_cmd() -> None:
    docs = build_corpus(MANIFEST, RAW_DIR, get_settings().corpus_dir)
    total_words = sum(len(d.text.split()) for d in docs)
    print(f"Built {len(docs)} documents ({total_words:,} words) into {get_settings().corpus_dir}")
    for doc in docs:
        print(f"  {doc.doc_id:<34} {doc.date}  {len(doc.text.split()):>5} words  {doc.title[:60]}")


def ingest_cmd(rebuild: bool) -> None:
    settings = get_settings()
    docs = build_corpus(MANIFEST, RAW_DIR, settings.corpus_dir)
    chunks = chunk_corpus(docs, settings.chunk_size, settings.chunk_overlap)
    print(f"{len(docs)} documents -> {len(chunks)} chunks")

    embedder = Embedder(settings.embedding_model)
    store = create_store(settings)
    if rebuild:
        print("Clearing existing collection ...")
        store.reset()

    print(f"Embedding with {settings.embedding_model} (first run downloads the model) ...")
    batch = 64
    written = 0
    for start in range(0, len(chunks), batch):
        window = chunks[start : start + batch]
        vectors = embedder.embed_documents([c.text for c in window])
        written += store.upsert(window, vectors)
        print(f"  indexed {written}/{len(chunks)}", end="\r", flush=True)
    print(f"\nIndex now holds {store.count()} chunks in {settings.chroma_dir} ({store.backend})")


def status_cmd() -> None:
    settings = get_settings()
    docs = load_corpus(settings.corpus_dir)
    store = create_store(settings)
    payload = {
        "documents": len(docs),
        "words": sum(len(d.text.split()) for d in docs),
        "chunks": store.count(),
        "embedding_model": settings.embedding_model,
        "llm_provider": settings.llm_provider,
        "llm_configured": settings.llm_enabled,
        "chroma_dir": str(settings.chroma_dir),
        "vector_backend": store.backend,
    }
    print(json.dumps(payload, indent=2))


def ask_cmd(question: str, top_k: int | None) -> None:
    settings = get_settings()
    embedder = Embedder(settings.embedding_model)
    store = create_store(settings)
    engine = AnswerEngine(
        settings,
        Retriever(settings, store, embedder),
        LLMClient(settings),
    )
    answer = engine.answer(question, top_k=top_k)
    print(json.dumps(answer.model_dump(), indent=2, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli", description="The LKY Perspective pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("build-corpus", help="extract raw sources into clean text")
    ingest = sub.add_parser("ingest", help="build corpus and rebuild the vector index")
    ingest.add_argument("--rebuild", action="store_true", help="drop the existing collection first")
    sub.add_parser("status", help="show index statistics")
    ask = sub.add_parser("ask", help="ask one question")
    ask.add_argument("question")
    ask.add_argument("--top-k", type=int, default=None)

    args = parser.parse_args(argv)

    if args.command == "build-corpus":
        build_corpus_cmd()
    elif args.command == "ingest":
        ingest_cmd(args.rebuild)
    elif args.command == "status":
        status_cmd()
    elif args.command == "ask":
        ask_cmd(args.question, args.top_k)
    return 0


if __name__ == "__main__":
    sys.exit(main())
