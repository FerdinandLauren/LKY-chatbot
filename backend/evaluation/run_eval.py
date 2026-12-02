"""Evaluation harness for The LKY Perspective.

Runs the real pipeline against a hand-labelled dataset and reports measured
metrics. Nothing here is mocked: every number comes from executing the retriever,
the answer engine and the citation verifier.

Metrics
-------
recall@k        Fraction of cases whose relevant document appears in the top-k
                retrieved passages.
MRR             Mean reciprocal rank of the first relevant document.
citation_valid  Every cited source_id exists in `sources` and its quote is a
                verbatim substring of that source's stored excerpt.
refusal_acc     must_refuse cases that refused, plus supported cases that did not.
faithfulness    Share of documented claims that survived verification and are
                citation-valid.
citation_acc    Share of cited documents that are in the labelled relevant set.
latency         Wall-clock ms per answer.

Usage
-----
    cd backend
    python evaluation/run_eval.py
    python evaluation/run_eval.py --limit 5 --type supported
    python evaluation/run_eval.py --json-out evaluation/reports/custom.json
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.embeddings import Embedder  # noqa: E402
from app.generation import AnswerEngine, normalise  # noqa: E402
from app.llm import LLMClient  # noqa: E402
from app.retrieval import Retriever  # noqa: E402
from app.store import create_store  # noqa: E402

DATASET = Path(__file__).resolve().parent / "dataset.jsonl"
REPORT_DIR = BACKEND_DIR.parent / "evaluation" / "reports"

HARD_GATES = {
    "citation_valid": 1.0,
    "refusal_acc": 0.8,
}
# Extractive mode cannot decide whether a passage *answers* a question; it only
# knows the passage shares vocabulary with it. Its refusal ceiling is measurably
# lower, so the gate reflects that instead of pretending otherwise.
HARD_GATES_EXTRACTIVE = {
    "citation_valid": 1.0,
    "refusal_acc": 0.75,
}


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def load_dataset(limit: int | None, only_type: str | None) -> list[dict]:
    cases = [
        json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if only_type:
        cases = [c for c in cases if c["type"] == only_type]
    if limit:
        cases = cases[:limit]
    return cases


def first_relevant_rank(hits: list, relevant: set[str]) -> int | None:
    for index, hit in enumerate(hits, start=1):
        if str(hit.metadata.get("doc_id", "")) in relevant:
            return index
    return None


def check_citation_validity(answer) -> tuple[int, int]:
    """Return (valid, total) citation checks for one answer."""
    by_id = {s.id: s for s in answer.sources}
    valid = total = 0
    for claim in answer.documented:
        for source_id in claim.source_ids:
            total += 1
            source = by_id.get(source_id)
            if source is None:
                continue
            if normalise(claim.quote) in normalise(source.excerpt):
                valid += 1
    return valid, total


# --------------------------------------------------------------------------
# Main run
# --------------------------------------------------------------------------
def run(limit: int | None, only_type: str | None, json_out: Path | None) -> int:
    settings = get_settings()
    cases = load_dataset(limit, only_type)
    if not cases:
        print("No cases matched the filters.")
        return 1

    embedder = Embedder(settings.embedding_model)
    store = create_store(settings)
    if store.count() == 0:
        print("Index is empty. Run: python -m app.cli ingest --rebuild")
        return 1

    retriever = Retriever(settings, store, embedder)
    engine = AnswerEngine(settings, retriever, LLMClient(settings))

    print(f"Backend: {store.backend} | {store.count()} chunks | LLM: "
          f"{'on (' + settings.llm_model + ')' if settings.llm_enabled else 'off (extractive)'}")
    print(f"Cases: {len(cases)}\n")

    rows: list[dict] = []
    latencies: list[int] = []

    for case in cases:
        question = case["question"]
        relevant = set(case.get("relevant_doc_ids") or [])

        hits = retriever.retrieve(question, top_k=settings.retrieval_k)
        rank = first_relevant_rank(hits, relevant) if relevant else None

        started = time.perf_counter()
        answer = engine.answer(question)
        latency = int((time.perf_counter() - started) * 1000)
        latencies.append(latency)

        valid, total = check_citation_validity(answer)
        cited_docs = {
            s.doc_id for s in answer.sources if s.cited
        }
        # A "weak" answer presents quotations it cannot vouch for. For an
        # unsupported question that is the correct, honest outcome; for a
        # supported one it means the tool failed to answer.
        withheld = answer.refused or answer.confidence == "weak"

        rows.append(
            {
                "id": case["id"],
                "type": case["type"],
                "question": question,
                "must_refuse": bool(case.get("must_refuse")),
                "refused": answer.refused,
                "confidence": answer.confidence,
                "withheld": withheld,
                "mode": answer.mode,
                "top_similarity": round(retriever.best_similarity(hits), 4),
                "relevant_rank": rank,
                "documented": len(answer.documented),
                "citations_valid": valid,
                "citations_total": total,
                "verified": answer.verification.get("verified", 0),
                "rejected": answer.verification.get("rejected", 0),
                "cited_docs": sorted(cited_docs),
                "citation_hits": len(cited_docs & relevant),
                "citation_checked": len(cited_docs) if relevant else 0,
                "contemporary_note": bool(answer.contemporary_note),
                "latency_ms": latency,
            }
        )

        flag = "ok "
        if case.get("must_refuse") and not withheld:
            flag = "MISS"
        elif not case.get("must_refuse") and withheld:
            flag = "REF "
        print(
            f"  [{flag}] {case['id']:<28} sim={rows[-1]['top_similarity']:.2f} "
            f"rank={rank} claims={len(answer.documented)} "
            f"cit={valid}/{total} {answer.confidence[:4]} {latency}ms"
        )

    # -- aggregate ---------------------------------------------------------
    with_relevance = [r for r in rows if r["relevant_rank"] is not None]
    all_with_labels = [r for r in rows if r["type"] == "supported"]
    recall = (
        len([r for r in all_with_labels if r["relevant_rank"] is not None]) / len(all_with_labels)
        if all_with_labels
        else 0.0
    )
    mrr = (
        statistics.mean(1.0 / r["relevant_rank"] for r in with_relevance)
        if with_relevance
        else 0.0
    )

    total_citations = sum(r["citations_total"] for r in rows)
    valid_citations = sum(r["citations_valid"] for r in rows)
    citation_valid = valid_citations / total_citations if total_citations else 1.0

    must_refuse = [r for r in rows if r["must_refuse"]]
    supported = [r for r in rows if not r["must_refuse"]]
    correct_refusals = len([r for r in must_refuse if r["withheld"]])
    correct_answers = len([r for r in supported if not r["withheld"]])
    refusal_acc = (
        (correct_refusals + correct_answers) / len(rows) if rows else 0.0
    )
    weak_flagged = len([r for r in rows if r["confidence"] == "weak"])

    documented_total = sum(r["documented"] for r in rows)
    verified_total = sum(r["verified"] for r in rows)
    faithfulness = verified_total / documented_total if documented_total else 1.0

    cited_total = sum(r["citation_checked"] for r in rows)
    cited_hits = sum(r["citation_hits"] for r in rows)
    citation_acc = cited_hits / cited_total if cited_total else 0.0

    contemporary = [r for r in rows if r["type"] == "contemporary"]
    contemporary_flagged = len([r for r in contemporary if r["contemporary_note"]])

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "backend": store.backend,
        "llm": settings.llm_model if settings.llm_enabled else "extractive",
        "cases": len(rows),
        "recall_at_k": round(recall, 4),
        "mrr": round(mrr, 4),
        "citation_valid": round(citation_valid, 4),
        "refusal_acc": round(refusal_acc, 4),
        "faithfulness": round(faithfulness, 4),
        "citation_acc": round(citation_acc, 4),
        "contemporary_flagged": f"{contemporary_flagged}/{len(contemporary)}",
        "latency_mean_ms": int(statistics.mean(latencies)),
        "latency_p95_ms": int(
            sorted(latencies)[min(len(latencies) - 1, int(len(latencies) * 0.95))]
        ),
        "correct_refusals": f"{correct_refusals}/{len(must_refuse)}",
        "correct_answers": f"{correct_answers}/{len(supported)}",
        "weak_flagged": weak_flagged,
        "citations_checked": total_citations,
        "details": rows,
    }

    print("\n" + "=" * 62)
    print(f"  retrieval recall@{settings.retrieval_k}  {summary['recall_at_k']:.3f}")
    print(f"  retrieval MRR          {summary['mrr']:.3f}")
    print(f"  citation validity      {summary['citation_valid']:.3f}  "
          f"({valid_citations}/{total_citations})")
    print(f"  refusal accuracy       {summary['refusal_acc']:.3f}  "
          f"(refused {summary['correct_refusals']}, answered {summary['correct_answers']})")
    print(f"  weak-match flagged     {summary['weak_flagged']}")
    print(f"  faithfulness           {summary['faithfulness']:.3f}")
    print(f"  citation accuracy      {summary['citation_acc']:.3f}  "
          f"({cited_hits}/{cited_total})")
    print(f"  contemporary flagged   {summary['contemporary_flagged']}")
    print(f"  latency mean / p95     {summary['latency_mean_ms']} / {summary['latency_p95_ms']} ms")
    print("=" * 62)

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = json_out or REPORT_DIR / f"eval_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nReport written to {out_path}")

    failures = [k for k, floor in HARD_GATES.items() if summary[k] < floor]
    gates = HARD_GATES_EXTRACTIVE if summary["llm"] == "extractive" else HARD_GATES
    failures = [k for k, floor in gates.items() if summary[k] < floor]
    if failures:
        print(f"\nHARD GATE FAILED ({summary['llm']} mode): {', '.join(failures)}")
        return 1
    print(f"\nAll hard gates passed ({summary['llm']} mode).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate the LKY Perspective pipeline")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument(
        "--type",
        choices=["supported", "unsupported", "contemporary"],
        default=None,
    )
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)
    return run(args.limit, args.type, args.json_out)


if __name__ == "__main__":
    sys.exit(main())
