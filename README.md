# The LKY Perspective

An evidence-grounded question-answering tool built over a curated corpus of Lee Kuan Yew's
public speeches and interviews. Ask it what he argued about leadership, geopolitics, economics,
governance or language, and it answers by quoting the archived record — and refuses when the
record does not cover the question.

The design principle is narrow on purpose: **the model proposes, the server verifies.** No claim
reaches the reader unless it is backed by a verbatim quotation from a passage that was actually
retrieved from the corpus.

---

## What it does

- Retrieves the most relevant passages from 12 public National Archives of Singapore records
  (1966–2010, ~22,000 words) using local embeddings and an exact cosine index.
- Answers in two clearly separated registers: **Documented** (verbatim quotations, each with a
  numbered citation) and **Interpretation** (AI inference, visually subordinate, explicitly labelled).
- Refuses rather than guesses when retrieval falls below a relevance floor, or when the language
  model cannot tie its answer to a real quotation.
- Flags present-day and post-2015 questions, because Lee Kuan Yew died in March 2015 and the
  corpus cannot contain a view on later events.
- Runs with **no API key at all** in extractive mode: it still quotes the sources verbatim, it just
  does not synthesise prose.

<!-- screenshot: docs/screenshots/answer.png -->
![The LKY Perspective answering a question, with verbatim quotations and the source rail](docs/screenshots/answer.png)

---

## Architecture

```mermaid
flowchart LR
    RAW["backend/data/raw<br/>HTML + PDF records"] --> CORPUS["corpus.py<br/>extract + clean"]
    CORPUS --> CHUNK["chunking.py<br/>900 chars / 150 overlap"]
    CHUNK --> EMB["embeddings.py<br/>bge-small-en-v1.5 (ONNX)"]
    EMB --> STORE["store.py<br/>ChromaDB or exact NumPy"]
    Q["User question"] --> RET["retrieval.py<br/>vector + lexical blend"]
    STORE --> RET
    RET --> GEN["generation.py<br/>prompt + LLM adapter"]
    GEN --> VER{"Verbatim<br/>quote check"}
    VER -->|pass| OUT["Answer<br/>documented + interpretation"]
    VER -->|fail| DROP["Claim dropped<br/>and counted"]
    VER -->|below floor| REFUSE["Refusal"]
```

Each stage is an independent module with no hidden framework control flow, so retrieval can be
evaluated in isolation and the prompt can be changed without touching storage.

---

## Quickstart (Windows PowerShell)

Prerequisites: **Python 3.11+** and **Node 20+**.

```powershell
git clone https://github.com/FerdinandLauren/LKY-chatbot.git
cd LKY-chatbot

# 1. Python environment
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt

# 2. Build the corpus and the vector index
cd backend
python -m app.cli ingest --rebuild
```

The first ingest downloads a ~66 MB ONNX embedding model into `backend/data/models/` and prints:

```
12 documents -> 217 chunks
Index now holds 217 chunks in ...\backend\data\chroma (numpy)
```

```powershell
# 3. Run the API (leave this terminal open)
python -m uvicorn app.main:app --reload --port 8000

# 4. In a second terminal, run the UI
cd ..\frontend
npm install
npm run dev
```

Open <http://localhost:3000>. The header shows how many documents and passages are indexed; if it
says *Backend offline*, the API is not running on port 8000.

Useful CLI commands, from `backend/`:

```powershell
python -m app.cli status                     # what is indexed
python -m app.cli ask "Why did he value integrity in government?"
python -m app.cli build-corpus               # re-extract text without re-embedding
```

---

## Configuring a language model

Every setting is an environment variable prefixed `LKY_`, read from the process environment or a
`.env` file at the repository root. Without an LLM the app runs in **extractive mode**.

| Variable | Default | Purpose |
| --- | --- | --- |
| `LKY_LLM_PROVIDER` | `none` | `openai` (any [OI]-compatible endpoint), `anthropic`, or `none` |
| `LKY_LLM_BASE_URL` | `https://api.openai.com/v1` | Provider base URL |
| `LKY_LLM_API_KEY` | – | API key; unset means extractive mode |
| `LKY_LLM_MODEL` | `gpt-4o-mini` | Model identifier |
| `LKY_LLM_MODELS` | – | Optional comma-separated fallback chain, tried only on availability/rate-limit/timeout/5xx failures |
| `LKY_LLM_API_KEY_OPTIONAL` | `false` | Allow an empty key for a local gateway that does not authenticate |
| `LKY_LLM_TEMPERATURE` | `0.2` | Sampling temperature |
| `LKY_LLM_MAX_TOKENS` | `4000` | Response budget; reasoning models need headroom |
| `LKY_LLM_TIMEOUT_SECONDS` | `120` | Request timeout |
| `LKY_RETRIEVAL_K` | `6` | Passages retrieved per question |
| `LKY_MIN_RELEVANCE` | `0.42` | Cosine floor below which the pipeline refuses |
| `LKY_VECTOR_BACKEND` | `auto` | `auto`, `chroma`, or `numpy` |
| `LKY_EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Embedding model |
| `LKY_CHUNK_SIZE` / `LKY_CHUNK_OVERLAP` | `900` / `150` | Chunking, in characters |

**[OI] or any compatible gateway**

```powershell
$env:LKY_LLM_PROVIDER="openai"
$env:LKY_LLM_BASE_URL="https://api.openai.com/v1"
$env:LKY_LLM_MODEL="gpt-4o-mini"
$env:LKY_LLM_API_KEY="sk-..."
```

**Local model through Ollama** (no data leaves the machine)

```powershell
$env:LKY_LLM_PROVIDER="openai"
$env:LKY_LLM_BASE_URL="http://localhost:11434/v1"
$env:LKY_LLM_MODEL="qwen2.5:7b"
$env:LKY_LLM_API_KEY="ollama"   # any non-empty value
```

**Anthropic**

```powershell
$env:LKY_LLM_PROVIDER="anthropic"
$env:LKY_LLM_BASE_URL="https://api.anthropic.com"
$env:LKY_LLM_MODEL="claude-sonnet-4-20250514"
$env:LKY_LLM_API_KEY="sk-ant-..."
```

Because the client speaks the plain chat-completions wire format, Groq, Together, DeepSeek,
OpenRouter, LM Studio and vLLM all work through the same three variables.

**9Router free models** (local gateway, no paid fallback)

[9Router](https://github.com/decolua/9router) exposes OpenCode Free models under the `oc/`
namespace at `http://localhost:20128/v1`. Install it with `npm install -g 9router && 9router`,
connect **OpenCode Free** in the dashboard, then copy the gateway key:

```powershell
$env:LKY_LLM_PROVIDER="openai"
$env:LKY_LLM_BASE_URL="http://localhost:20128/v1"
$env:LKY_LLM_MODEL="oc/deepseek-v4.1-flash-free"
$env:LKY_LLM_MODELS="oc/hy4-flash-free,oc/mimo-v2.6-flash-free"
$env:LKY_LLM_API_KEY="sk-..."   # from the 9Router dashboard
```

The backend lists the live free catalogue at `GET /api/models`, and the chat UI shows a
model selector. Only `oc/` ids are offered or accepted, so a request cannot switch the app
to a paid model. If 9Router is down or a model is unavailable, the app degrades to
extractive mode and says so instead of failing the question. Full setup, verified model
ids and troubleshooting: [`docs/9ROUTER.md`](docs/9ROUTER.md).

---

## How hallucination is controlled

Four independent layers, in order of application:

1. **Retrieval floor.** If no retrieved passage reaches `LKY_MIN_RELEVANCE`, the pipeline returns a
   refusal *before any LLM call is made*. An unsupported question costs nothing and cannot be
   talked into an answer.
2. **Verbatim quote verification.** The model must return, for each documented claim, a quote and a
   source id. The server re-checks that the quote is a substring of the stored chunk text
   (whitespace- and typography-normalised). Quotes that fail are dropped and counted; the count is
   shown to the reader as *"N unverifiable dropped"*.
3. **Structural separation.** Documented claims and interpretation are separate fields in the
   response schema and separate visual treatments in the UI. If the model returns no verifiable
   quote, the answer is withheld rather than shown unverified.
4. **Temporal awareness.** Questions about the present day, or about events after March 2015, are
   flagged; the answer is limited to what he argued earlier and the extension is labelled
   interpretation.

**Honest limits.** Verification proves a quotation is real, not that it is the *most* relevant or
that the paraphrase in `claim` is fair. Retrieval can miss a passage that would have answered the
question, which produces a refusal rather than a wrong answer — a deliberate trade-off. The corpus
is twelve documents, not a complete archive, so absence of evidence here is not evidence of absence.
Without a language model configured, the tool cannot tell an answer from a merely related passage;
it labels those as unconfirmed instead of asserting them (see the evaluation results below).

---

## Project structure

```
LKY Chatbot/
├── backend/
│   ├── app/
│   │   ├── config.py        # LKY_* settings
│   │   ├── catalog.py       # free-model discovery (/api/models)
│   │   ├── corpus.py        # HTML/PDF extraction, cleaning, manifest
│   │   ├── chunking.py      # heading-aware splitter with overlap
│   │   ├── embeddings.py    # fastembed / bge-small-en-v1.5
│   │   ├── store.py         # ChromaDB + exact NumPy fallback
│   │   ├── retrieval.py     # hybrid rank, per-document diversity
│   │   ├── generation.py    # prompt, verification, extractive fallback
│   │   ├── llm.py           # OpenAI-compatible + Anthropic adapters
│   │   ├── models.py        # Pydantic schemas
│   │   ├── main.py          # FastAPI app
│   │   └── cli.py           # ingest / status / ask
│   ├── data/
│   │   ├── raw/             # original NAS records (committed)
│   │   ├── sources.json     # curated manifest with provenance
│   │   ├── corpus/          # generated clean text (gitignored)
│   │   └── models/          # cached ONNX model (gitignored)
│   ├── evaluation/          # labelled dataset + metrics harness
│   └── tests/               # pytest suite
├── frontend/                # Next.js App Router + TypeScript + Tailwind
├── docs/                    # requirements, architecture, sources, UI spec
└── README.md
```

---

## Tests and evaluation

```powershell
cd backend
python -m pytest -q                  # unit tests: chunking, verification, retrieval, API
python evaluation/run_eval.py        # retrieval recall/MRR, citation validity, refusal accuracy
```

The evaluation harness runs the real pipeline against a hand-labelled dataset of 20 cases
(12 supported, 5 unsupported, 3 contemporary) and writes a JSON report to `evaluation/reports/`.
Scores are produced by running the code; nothing is hardcoded.

### Measured results

Run on this repository's corpus (217 chunks, 12 documents), 20 cases, `bge-small-en-v1.5`.

| Metric | Extractive (no LLM) | With an LLM configured |
| --- | --- | --- |
| Retrieval recall@6 | 1.000 | 1.000 |
| Retrieval MRR | 0.967 | 0.967 |
| Citation validity (verbatim) | 1.000 (42/42) | 1.000 (48/48) |
| Refusal accuracy | 0.750 (4/5 unsupported withheld) | **1.000 (5/5)** |
| Faithfulness | 1.000 | 1.000 |
| Citation accuracy | 0.565 (13/23) | 0.700 (14/20) |
| Contemporary questions flagged | 3/3 | 3/3 |
| Latency mean / p95 | 9 / 13 ms | 11.2 / 25.7 s |

**How to read this honestly.**

- **Citation validity of 1.000 is partly structural.** In extractive mode every quote is sliced
  from the retrieved chunk, so it is a tautology; the meaningful test of the verifier is the LLM
  run, where 48 model-proposed quotes were checked against stored text and all 48 passed.
- **Extractive mode cannot meet the refusal requirement.** Deciding whether a passage *answers* a
  question rather than merely shares vocabulary with it needs a language model. Measured coverage
  for supported and unsupported questions overlaps between 0.20 and 0.40, so no threshold separates
  them cleanly. The harness therefore gates extractive mode at 0.75 and LLM mode at 0.80, and
  extractive answers below the coverage floor are returned as **unconfirmed matches** rather than
  presented as answers.
- **Citation accuracy is the weakest number.** Answers often quote a second, genuinely related
  document when only one was labelled relevant, so the metric penalises useful evidence. It is
  reported as measured rather than narrowed to flatter the score.
- LLM-mode latency is dominated by provider round-trips (11 s mean), not retrieval (9 ms).

Reproduce with:

```powershell
cd backend
python evaluation/run_eval.py                 # extractive, no key needed
python evaluation/run_eval.py --type supported --limit 5
```

---

## Stack decisions

**Hand-rolled pipeline instead of LangChain or LlamaIndex.** The pipeline is six narrow modules with
one job each. LangChain would add a large transitive dependency tree and hide the retrieval and
prompt logic behind abstractions, which is exactly what has to stay inspectable when the core
product claim is "every quote is verifiable". Frameworks earn their keep when you need many
document parsers, agent routing, or multi-index orchestration; none of that is present here.

**fastembed instead of sentence-transformers.** `sentence-transformers` pulls in PyTorch (~2 GB) to
run a 33M-parameter model. fastembed runs the same `BAAI/bge-small-en-v1.5` weights through ONNX
Runtime on CPU, needs no API key, and keeps the install small enough for a laptop.

**ChromaDB, with an exact NumPy fallback.** Chroma is the configured default and gives a familiar
persistent store. On some Windows builds its bundled Rust SQLite binding fails to open a database
file (`SQLITE_CANTOPEN`) even when Python's own `sqlite3` writes fine. Rather than ship a project
that cannot start, `LKY_VECTOR_BACKEND=auto` probes Chroma once and falls back to an exact cosine
index persisted as `vectors.npy` + `chunks.jsonl`. At 217 chunks an exact scan is both faster and
exactly reproducible, so this is a platform workaround, not a retrieval-quality downgrade.

**Provider-agnostic LLM over raw `httpx`.** Two wire formats cover essentially every deployment
target, and skipping the vendor SDKs keeps the dependency tree auditable.

**Next.js + TypeScript + Tailwind.** The UI is a single conversational screen with a source
inspector; the App Router gives static rendering and a dev proxy to the API without extra config.

---

## Corpus and licensing

The corpus is twelve public records published by the **National Archives of Singapore** (National
Library Board), listed with full provenance in [`docs/SOURCES.md`](docs/SOURCES.md). Text is used
verbatim; nothing is paraphrased, reconstructed or generated. Copyright in the underlying speeches
remains with the publisher. Deliberately excluded: copyrighted book text, paywalled articles, and
any material that could not be verified against a primary record.

This is an independent research and educational project. It is **not affiliated with, authorised by,
or endorsed by** the Lee Kuan Yew family, the Government of Singapore, the National Library Board,
or any political party. It is not a simulation of Lee Kuan Yew and does not claim to speak for him.

---

## Known limitations

- Corpus coverage is twelve documents; many genuine questions will correctly return a refusal.
- PDF-extracted text retains hard line breaks, which occasionally surfaces inside a quotation.
- Verification checks that a quote exists, not that the surrounding paraphrase is the best reading.
- No conversation memory beyond the last few turns, and no multi-document synthesis across eras.
- Extractive mode cannot summarise; it can only present ranked verbatim quotations.

## Roadmap

- Expand the corpus with more NAS records and an era filter in the UI.
- Add adjacent-chunk expansion so a quotation is never cut mid-argument.
- Optional reranker for retrieval quality on longer queries.
- Ragas-based faithfulness scoring alongside the deterministic metrics.
