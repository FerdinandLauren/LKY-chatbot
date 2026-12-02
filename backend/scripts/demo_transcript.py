"""Capture compact, real transcripts for documentation."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings
from app.embeddings import Embedder
from app.generation import AnswerEngine
from app.llm import LLMClient
from app.retrieval import Retriever
from app.store import create_store

settings = get_settings()
engine = AnswerEngine(
    settings,
    Retriever(settings, create_store(settings), Embedder(settings.embedding_model)),
    LLMClient(settings),
)

QUESTIONS = [
    "Why did Lee Kuan Yew think integrity was essential to government?",
    "What did he say Singapore had to do to stay ahead as an aviation hub?",
    "What did Lee Kuan Yew say about cryptocurrency regulation in 2024?",
]

for q in QUESTIONS:
    a = engine.answer(q)
    print("=" * 78)
    print("Q:", q)
    print(f"mode={a.mode} refused={a.refused} confidence={a.confidence} "
          f"verified={a.verification.get('verified')}/{a.verification.get('proposed')} "
          f"latency={a.latency_ms}ms")
    if a.refused:
        print("REFUSAL:", a.refusal_reason)
    for c in a.documented:
        print(f"\n  CLAIM: {c.claim}")
        print(f"  QUOTE: \"{c.quote}\"")
        print(f"  CITE:  {c.source_ids}")
    if a.interpretation:
        print(f"\n  INTERPRETATION: {a.interpretation}")
    if a.uncertainty:
        print(f"\n  LIMITS: {a.uncertainty}")
    if a.contemporary_note:
        print(f"\n  TEMPORAL: {a.contemporary_note}")
    print("\n  SOURCES:")
    for s in a.sources:
        if s.cited:
            print(f"    [{s.id}] {s.title} ({s.date}) sim={s.similarity}")
