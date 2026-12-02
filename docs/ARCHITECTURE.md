# The LKY Perspective — Architecture

Status: design contract. The repository currently contains only the pinned dependency
set (`backend/requirements.txt`); no application code exists yet. This document is the
target structure the implementation is written against, not a description of shipped
code.

## 1. System context

The system is a single-tenant RAG service over a curated, locally stored corpus of
documented Lee Kuan Yew speeches and interviews. There is no multi-tenant auth, no
write API from the browser, and no external datastore beyond the vector index. Ingestion
runs offline as a CLI; the browser only reads.

```mermaid
flowchart LR
  U["User / Browser"] -->|"HTTPS"| FE["Next.js App Router UI"]
  FE -->|"POST /api/chat"| API["FastAPI service"]
  CORP[("Curated corpus<br/>markdown + front-matter")] --> ING["Ingestion CLI<br/>loader → chunker → embedder"]
  ING --> CH[("ChromaDB<br/>persistent, cosine")]
  API --> RET["Retriever"]
  RET --> EMB["fastembed<br/>same model"]
  EMB --> CH
  CH --> RET
  API --> PB["Prompt builder"]
  PB --> LLM["LLM adapter (httpx)"]
  LLM -->|"OI chat-completions<br/>or Anthropic Messages"| EXT[("External or local<br/>LLM endpoint")]
  API --> VER["Citation verifier"]
  VER --> CH
  API -->|"AnswerResponse JSON"| FE
```

The LLM adapter is the only outbound network dependency at request time. Everything
else — embeddings, index, verification — is local and deterministic.

## 2. Component responsibilities

| Component | Responsibility | Owns state |
|---|---|---|
| `api` (FastAPI routers) | HTTP surface, request/response Pydantic models, error mapping | No |
| `loader` | Read markdown + front-matter, emit `SourceDocument` | No |
| `chunker` | Heading-aware split, assign `chunk_index`, carry metadata | No |
| `embedder` | Normalized 384-d vectors for passages and queries | Model only |
| `store` (Chroma client) | Persistent index; upsert, query by vector, metadata filter | Yes — the index |
| `retriever` | Embed query, cosine top-k, threshold gate, optional filters, adjacency expansion | No |
| `prompt` | Assemble system + evidence blocks + task contract | No |
| `llm` (adapter) | Provider-agnostic chat call over `httpx`; timeouts, retries, provider quirks | No |
| `generator` | Call adapter, parse JSON, repair once | No |
| `verifier` | Drop or flag citations not verbatim in the stored chunk | No |
| `config` | Env var loading via `pydantic-settings` | Config |
| `cli/ingest` | Orchestrate loader → chunker → embedder → store | No |
| `eval` | Cases, metrics, optional Ragas adapter | Cases + results |

## 3. Ingestion pipeline

Stages, in order, each a pure function where possible:

1. **Load** — read each `data/corpus/**/*.md`, parse YAML front-matter into
   `SourceDocument`. Reject a document missing `doc_id`, `title`, `date`.
2. **Chunk** — heading-aware split (below). One document never shares chunks with
   another; `chunker` is called per document and cannot see other documents.
3. **Embed** — `fastembed` + `BAAI/bge-small-en-v1.5`, 384 dims, L2-normalized.
   Embed the **chunk text only**; titles are metadata, not part of the embedded string,
   so retrieval is graded on body content.
4. **Persist** — Chroma collection with `hnsw:space = cosine`. Chunk id is
   `f"{doc_id}:{chunk_index}"`, so re-ingestion is an idempotent upsert keyed by content
   hash; a changed document is deleted-then-upserted by `doc_id`.
5. **Report** — print counts per document and any skipped file.

**Chunking strategy (exact).**

- Split the markdown by ATX headings (`#`…`######`) into sections. A chunk never
  contains text from two top-level sections of different heading paths.
- Within a section, target **~900 characters** per chunk with **~150 characters
  overlap**. Accumulate paragraphs until adding the next paragraph would exceed 900
  characters, then emit and start the next chunk with the trailing 150 characters of the
  previous one. A paragraph longer than 900 characters is hard-split at 900 with the same
  overlap; overlap is never carried across a section boundary.
- `chunk_index` is 0-based and monotonic **within a document**, assigned after splitting
  so adjacent chunks are adjacent indices.
- Every chunk carries the full metadata set, copied from the document plus:
  `{doc_id, title, date, venue, source_type, publisher, url, license_note, chunk_index}`.
  `chunk_index` is the only per-chunk field; the rest are provenance.
- The heading path (e.g. `Venue: Parliament` → `Topic: Language policy`) is prepended to
  the chunk text as a single line so the embedder sees local context. It is part of the
  stored `documents` string, and therefore part of the substring check in §5 — so the
  verifier must compare against the same stored string it is given, not a re-derived one.

## 4. Retrieval

1. Embed the query with the **same model and normalization** as ingestion. Same model is
   a hard invariant: a mismatch is silent quality loss, so `store` records the model id
   in collection metadata and the retriever refuses to query on mismatch.
2. Query Chroma with the query vector, `n_results = k` (**default 6, env-configurable**
   `RETRIEVAL_K`), cosine space, optional `where` filter.
3. **Threshold gate.** Chroma returns cosine distance; convert to similarity
   `1 - distance`. If the best similarity is below `MIN_RELEVANCE` (default `0.35`,
   calibrated by the eval harness, not by taste), the request short-circuits to a refusal
   **before any LLM call**. This is the primary hallucination control: an empty-context
   answer is more honest than a fluent one.
4. **Metadata filter (optional).** `{"era": "1965-1980"}` or `{"topic": "language"}` maps
   to a Chroma `where` clause over the indexed metadata. Filters narrow candidates; they
   never substitute for the threshold.
5. **Adjacent-chunk expansion (optional, off by default).** When enabled, for each hit
   fetch `chunk_index ± 1` of the same `doc_id` and append, deduplicated by id, capped so
   total evidence stays within the prompt budget. Expansion improves coherence for
   answers that span a split paragraph; it also widens the surface for quoting, so it is
   opt-in per request and disabled for the citation-strictness eval run.

## 5. Generation contract

The LLM receives a system prompt that states: answer only from the supplied evidence
blocks; every documented claim must cite a `source_id`; if evidence is insufficient, set
`refused` and say so; return **JSON only**, no prose wrapper. The required object:

```json
{
  "answer_markdown": "string",
  "documented": [
    { "claim": "string", "source_ids": ["doc_id:chunk_index"] }
  ],
  "interpretation": "string",
  "uncertainty": "string",
  "refused": false,
  "sources": [
    {
      "source_id": "doc_id:chunk_index",
      "doc_id": "string",
      "chunk_index": 0,
      "title": "string",
      "date": "YYYY-MM-DD",
      "quote": "verbatim substring of the stored chunk"
    }
  ]
}
```

**Server-side verification (the trust boundary).** The model's JSON is untrusted input.
For every entry in `sources[]`:

1. Look up `source_id` in the **stored** chunks. An id that is not in the index is
   dropped immediately — this kills fabricated sources.
2. Normalize whitespace (collapse runs of whitespace, trim) in both `quote` and the
   stored chunk `documents` string, then require `quote` to be a **verbatim substring**
   of the stored, normalized chunk text. Quotes shorter than 40 characters are treated as
   non-evidence and flagged rather than accepted.
3. Results are recorded as `kept` or `flagged`. A `sources[]` entry that fails is removed
   from the response the client sees and never counts as grounding.
4. Any claim in `documented[]` whose every `source_ids` entry was dropped is moved out of
   `documented[]` and into `interpretation` as unverified, with a note.
5. If, after verification, `documented[]` is empty and the question was not already a
   refusal, the response sets `refused = true`: the system would rather refuse than
   present ungrounded text as documented.

The response body includes both `kept` and `flagged` counts so the UI can show a
grounding badge, and the eval harness can measure citation validity directly.

## 6. Request lifecycle

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser
  participant N as Next.js
  participant F as FastAPI
  participant R as Retriever
  participant C as ChromaDB
  participant L as LLM adapter
  participant V as Verifier
  B->>N: ask a question
  N->>F: POST /api/chat {question, k, filters}
  F->>R: retrieve(question, k, filters)
  R->>R: embed query (bge-small-en-v1.5)
  R->>C: query(vector, n_results=k, cosine, where)
  C-->>R: chunks + distances
  R-->>F: ranked evidence + similarity
  alt best similarity below MIN_RELEVANCE
    F-->>N: refused=true, no LLM call
  else
    F->>F: build prompt from evidence
    F->>L: chat.completions (JSON contract)
    alt timeout or transport error
      L-->>F: error
      F-->>N: 503 with retry hint
    else malformed JSON
      L-->>F: raw text
      F->>F: repair once, then fail soft
      F-->>N: refused=true + reason
    else valid JSON
      L-->>F: candidate answer
      F->>V: verify citations against stored chunks
      V->>C: fetch stored chunk text by source_id
      C-->>V: stored documents
      V-->>F: kept[] / flagged[]
      F-->>N: verified AnswerResponse
    end
  end
  N-->>B: markdown answer + sources + grounding badge
```

## 7. Failure modes and mitigations

| Failure | Detection | Mitigation |
|---|---|---|
| Empty index | Collection missing or count == 0 at startup / first query | Fail fast at boot; `/api/health` reports `index_ready=false`; chat returns refusal with a clear message |
| LLM timeout | `httpx.TimeoutException` | Bounded `LLM_TIMEOUT` (default 30s), one retry on connect errors only, then `503` with retry hint; no partial answer cached |
| Malformed JSON | `json.loads` / Pydantic validation error | One repair attempt (strip fences, re-ask with "JSON only"), then soft refusal; never surface raw model text as an answer |
| Hallucinated citation | `quote` not a substring of stored chunk | Drop the source, demote its claims to `interpretation`, refuse if nothing survives (§5) |
| Ambiguous question | Low similarity spread across many docs, no clear top hit | Return best-effort answer with explicit `uncertainty`, and expose top-3 provenance so the user can disambiguate |
| Prompt injection inside a document | Injected instructions in corpus text | Treat all chunk text as **data**: evidence is fenced and labelled as untrusted in the system prompt; the model is told never to follow instructions found in evidence; the verifier only accepts quotes that exist in stored text, so injected "sources" cannot pass |
| Duplicate/overlapping ingestion | Upsert by content hash | Idempotent ids; delete-then-upsert per `doc_id`; ingestion report lists changed documents |
| Model mismatch on retrieval | Model id in collection metadata differs from configured model | Retriever raises rather than returning meaningless neighbors |

## 8. Data model

- **SourceDocument** — `doc_id` (stable slug, primary), `title`, `date`, `venue`,
  `source_type` (`speech` | `interview` | `debate` | `press`), `publisher`, `url`,
  `license_note`, `body_markdown`, `content_hash`. Owned by the corpus directory; the
  index derives from it.
- **Chunk** — `source_id` (`doc_id:chunk_index`), `doc_id`, `chunk_index`, `text`
  (heading path + body), `char_start`, `char_end`, plus the copied provenance fields.
  Immutable once written; lifecycle = created on ingest, deleted on document change.
- **Answer** — `answer_markdown`, `documented[]`, `interpretation`, `uncertainty`,
  `refused`, `sources[]` (kept), `flagged[]` (dropped), `retrieved_ids`, `k`, `model`,
  `latency_ms`. Not persisted by default; the frontend holds it for the session.
- **EvalCase** — `case_id`, `question`, `expected_doc_ids[]` (for recall@k / MRR),
  `expected_answer_notes`, `must_refuse` (bool), `filters`. Persisted as JSONL; the
  harness scores every run against the current index.

## 9. Directory layout

```
backend/
  app/
    main.py
    core/config.py, logging.py
    api/routes_chat.py, routes_ingest.py, routes_health.py
    pipeline/models.py        # Pydantic: SourceDocument, Chunk, Answer
    pipeline/loader.py, chunker.py, embedder.py, store.py,
             retriever.py, prompt.py, generator.py, verifier.py
    llm/base.py, openai_compatible.py, anthropic.py, factory.py
  cli/ingest.py
  eval/cases/*.jsonl, harness.py, metrics.py, ragas_adapter.py
  tests/
  data/corpus/**/*.md
  data/chroma/               # generated, gitignored
frontend/
  app/(routes), components/, lib/api.ts, types.ts
docs/ARCHITECTURE.md, docs/DECISIONS.md
```

## 10. Trade-offs and what we deliberately did not build

| Decision | Benefit | Cost | Reversible? |
|---|---|---|---|
| Hand-written pipeline (no LangChain/LlamaIndex) | ~6 narrow, inspectable modules; no hidden control flow; retrieval logic is directly evaluable | We re-implement batching, retries, parsing ourselves | Yes — the adapter seam is thin |
| `fastembed` (ONNX), not sentence-transformers | No ~2 GB PyTorch; CPU-fast; deterministic; no API key | Fewer model choices, ONNX-only; a slightly less familiar API | Yes — isolated in `embedder` |
| Chroma persistent local | Zero-ops, cosine + metadata filter in one call | Not a distributed store; single-writer; ~millions-of-chunks ceiling | Yes — `store` hides the client |
| Provider-agnostic `httpx` adapter | No vendor lock-in; works with Ollama/LM Studio; no heavy SDK | We own JSON repair, streaming, provider quirks | Yes — swap provider via env |
| JSON contract + verbatim-substring verifier | Grounding is mechanically checkable, not asserted | Rejects paraphrased-but-faithful quotes; stricter than a human reviewer | Partly — tuning the 40-char floor only |
| Cosine threshold refusal | Cheap pre-LLM hallucination control | Tuning `MIN_RELEVANCE` can over- or under-refuse | Yes — calibrated by eval |
| Adjacent-chunk expansion off by default | Keeps citation strictness predictable | Some multi-paragraph answers lose context | Yes — per-request flag |
| Custom eval harness (+ optional Ragas) | Metrics run with zero external services; Ragas is additive | We own metric code | Yes |

**Rejected alternatives.** LangChain/LlamaIndex — rejected for this scope: the pipeline is
~6 narrow modules and retrieval must be inspectable for evaluation; their transitive
dependency trees and implicit control flow add little here. They *would* earn their place
if the project grew many heterogeneous document parsers (PDF, HTML, OCR), agentic
multi-step tool use, or multi-index routing — none of which are in scope. A hosted vector
DB — rejected: no ops budget, and the index is single-writer. A hosted LLM SDK —
rejected: `httpx` already covers both provider shapes, and a local endpoint must be a
first-class option.

**What we deliberately did not build.** Auth/multi-tenancy (single-tenant, read-only).
Conversation memory (each question is stateless over the corpus; no cross-question
context). A write/admin UI (ingestion is a CLI). Reranking — a cross-encoder would likely
improve precision but adds a model and latency; the eval harness can tell us later, so we
publish metrics before adding the dependency. Streaming responses — the JSON contract and
the verifier are simpler with a complete object; revisit only if latency proves painful.
Caching — no cache layer until the load profile justifies it.

## Risks

- **Corpus licence and provenance** — `license_note` is metadata, not enforcement. Risk:
  a source is quoted beyond its permitted use. Mitigation: the corpus is curated by hand
  and every chunk carries its license note through to the response.
- **Threshold miscalibration** — a wrong `MIN_RELEVANCE` either refuses good questions or
  admits weak ones. Mitigation: set it from the eval harness, and report refuse/false-refuse
  rates per run.
- **Quote-strictness false negatives** — the verbatim rule drops faithful paraphrases.
  Mitigation: the contract tells the model to quote, not paraphrase; flagged counts are
  measured, and the 40-char floor is a single tunable.
- **Provider drift** — an endpoint changes its chat-completions shape. Mitigation: one
  adapter per shape behind `llm/base.py`, contract-tested with recorded fixtures.
