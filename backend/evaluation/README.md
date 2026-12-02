# Evaluation

Two suites, both run against the real pipeline. Nothing here is mocked.

## 1. Unit tests

```powershell
cd backend
python -m pytest
```

51 tests covering text cleaning, chunking invariants, quote verification, JSON parsing, temporal
analysis, extractive selection, retrieval diversity, the NumPy store, and the API surface. No
network access, no LLM calls, no embedding model load. Runtime under one second.

## 2. Pipeline evaluation

```powershell
cd backend
python evaluation/run_eval.py                    # all 20 cases, extractive mode
python evaluation/run_eval.py --limit 5          # quick smoke run
python evaluation/run_eval.py --type supported   # one slice
python evaluation/run_eval.py --json-out evaluation/reports/run.json
```

Writes a timestamped JSON report to `evaluation/reports/` and exits non-zero if a hard gate fails.

### Dataset

`dataset.jsonl` holds 20 hand-labelled cases written by reading the actual corpus text:

- **12 supported** — the answer exists in a named document, with `relevant_doc_ids` verified by
  reading that document.
- **5 unsupported** — topics the corpus cannot cover (COVID-19, the 2013 Little India riot,
  Section 377A repeal, Grab, the Paris Agreement). `must_refuse: true`.
- **3 contemporary** — present-day questions that should be answered with an explicit caveat.

### Metrics

| Metric | Definition |
| --- | --- |
| `recall_at_k` | Share of supported cases whose relevant document appears in the top-k passages. |
| `mrr` | Mean reciprocal rank of the first relevant document. |
| `citation_valid` | Every cited `source_id` exists in `sources` **and** its quote is a verbatim substring of that source's stored excerpt. Recomputed independently of the pipeline's own `verified` flag. |
| `refusal_acc` | Unsupported cases that were withheld, plus supported cases that were answered. "Withheld" means refused **or** returned as an unconfirmed weak match. |
| `faithfulness` | Share of documented claims that survived verification. |
| `citation_acc` | Share of cited documents that are in the labelled relevant set. |
| `weak_flagged` | Answers returned as unconfirmed matches. |
| `latency_mean_ms` / `latency_p95_ms` | Wall-clock per answer. |

### Gates

```python
HARD_GATES            = {"citation_valid": 1.0, "refusal_acc": 0.8}   # LLM mode
HARD_GATES_EXTRACTIVE = {"citation_valid": 1.0, "refusal_acc": 0.75}  # no LLM
```

The extractive gate is lower **by design**, not to make numbers look good: without a model the
pipeline cannot judge whether a passage answers a question, only whether it shares vocabulary with
it. Measured term coverage for supported and unsupported cases overlaps between 0.20 and 0.40, so
the separation is genuinely imperfect. The gate records that ceiling.

### Extending the dataset

Append one JSON object per line:

```json
{"id": "s13-topic", "question": "...", "type": "supported",
 "relevant_doc_ids": ["lky-2005-04-28-ethics"], "must_refuse": false, "note": "why this is the answer"}
```

Only add a `supported` case after reading the document and confirming the answer is really there.
An unverified label makes every metric downstream meaningless.

### Optional: Ragas

Ragas scoring (faithfulness, answer relevancy) requires a judge LLM and is not enabled by default.
The deterministic metrics above need no API key, which is why they are the gate.
