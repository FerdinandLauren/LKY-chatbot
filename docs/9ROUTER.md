# Running The LKY Perspective on 9Router free models

[9Router](https://github.com/decolua/9router) is a local OpenAI-compatible
router. It exposes many providers behind one endpoint at
`http://localhost:20128/v1`, including **OpenCode Free** models under the `oc/`
namespace. This project can use those models without changing any code: the
existing OpenAI-compatible adapter points at 9Router instead of a vendor API.

The application only ever offers and auto-selects ids in the `oc/` free
namespace. A paid model is never used as an automatic fallback.

---

## 1. Install and run 9Router

Requires Node.js 20+.

```powershell
npm install -g 9router
9router
```

The dashboard opens at <http://localhost:20128/dashboard>. In the dashboard:

1. Open **Providers**.
2. Connect **OpenCode Free** (no login required).
3. Open the endpoint/API-key settings and copy the generated key
   (`sk-...`). It is required by the gateway even though the upstream free
   provider needs no account.

The OpenAI-compatible API is then at `http://localhost:20128/v1`.

Verify it before touching this project:

```powershell
$env:ROUTER_KEY = "sk-..."   # paste the key from the dashboard
curl.exe http://localhost:20128/v1/models -H "Authorization: Bearer $env:ROUTER_KEY"
```

A JSON body with a `data` array means the gateway is up. If the command fails,
this project cannot connect either — fix 9Router first.

> Free-tier availability changes. The model list is live data, not a promise:
> re-check it with the command above or with `GET /api/models` below.

---

## 2. Configure the backend

Copy `.env.example` to `.env` at the repository root and fill in the key:

```dotenv
LKY_LLM_PROVIDER=openai
LKY_LLM_BASE_URL=http://localhost:20128/v1
LKY_LLM_MODEL=oc/deepseek-v4.1-flash-free
LKY_LLM_MODELS=oc/hy4-flash-free,oc/mimo-v2.6-flash-free,oc/iceman-free
LKY_LLM_API_KEY=sk-...
LKY_LLM_MAX_TOKENS=4000
```

`LKY_LLM_MODEL` is the primary model. `LKY_LLM_MODELS` is an optional,
comma-separated fallback chain, tried in order only when a model is
unavailable, rate-limited, times out or returns 5xx. Only ids listed in these
two variables (or chosen from the free list) are ever contacted.

`.env` is gitignored. Never put a real key in `.env.example`, the README, a
commit or a browser request.

For a gateway that genuinely accepts unauthenticated calls, set
`LKY_LLM_API_KEY_OPTIONAL=true` and leave the key empty.

---

## 3. Discover free models

The backend exposes the provider's live free-model catalogue:

```powershell
curl.exe http://localhost:8000/api/models
```

Response shape:

```json
{
  "models": [
    {
      "id": "oc/deepseek-v4.1-flash-free",
      "label": "oc/deepseek-v4.1-flash-free",
      "context_window": 131072,
      "max_output_tokens": 8192,
      "vision": false,
      "tools": true,
      "reasoning": true
    }
  ],
  "default": "oc/deepseek-v4.1-flash-free",
  "source": "provider",
  "error": null
}
```

- `source: "provider"` means the list came from 9Router.
- `source: "configured"` means discovery failed and the configured chain is
  returned instead; `error` explains why. Chat keeps working.
- Only `oc/` ids are returned. The full 9Router catalogue also contains paid
  providers, which are deliberately filtered out.

The chat UI shows the same list in a **Model** selector above the composer.
Choosing a model changes it for the next question only; the server validates
the id before use.

### Verified free models

Measured against a running 9Router instance on 2026-12-02. Availability can
change; the live `/api/models` response is authoritative.

| Model | Notes |
| --- | --- |
| `oc/deepseek-v4.1-flash-free` | Default. JSON-schema structured output and streaming verified. |
| `oc/hy4-flash-free` | JSON-schema structured output verified. |
| `oc/mimo-v2.6-flash-free` | JSON-schema structured output verified. |
| `oc/big-pickle` | Reasoning model; needs a generous `LKY_LLM_MAX_TOKENS` (4000+). |
| `oc/seaglass-alpha-free` | Reasoning model; needs a generous token budget. |
| `oc/iceman-free` | Plain completion verified. |
| `oc/flint-40b-free` | Plain completion verified. |
| `oc/nemotron-3.5-super-vl-free` | Vision-capable; plain completion verified. |
| `oc/nemotron-3.5-lightning-free` | Plain completion verified. |

Observed unavailable on that instance (do not configure these):
`oc/muse-spark-1.2-contributor-free`, `oc/muse-spark-1.3-contributor-free`,
`oc/union-alpha` (upstream "Model is unavailable") and `oc/jev-1.13-free`
("Model does not support this protocol"). They remain in `/v1/models`; the
provider's catalogue is not a guarantee that a model will answer.

---

## 4. Run both applications

```powershell
# Terminal 1 — 9Router
9router

# Terminal 2 — backend
cd backend
..\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --port 8000

# Terminal 3 — frontend
cd frontend
npm install
npm run dev
```

Then open <http://localhost:3000>, pick a model, and ask a question. The answer
footer shows the model that actually answered (for example
`oc/deepseek-v4.1-flash-free`), which is the quickest proof that 9Router served
the request.

If 9Router is unreachable, the app does not fail the request: it falls back to
extractive mode, quoting retrieved passages verbatim and explaining that the
model was unavailable.

---

## 5. Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `connection refused` / `ConnectError` | 9Router is not running, or the base URL is wrong. Start it with `9router`; the URL must end in `/v1`. |
| HTTP 401 / `invalid key` | The key is missing or stale. Copy it again from the dashboard into `LKY_LLM_API_KEY`. Restart the backend: settings are read once at startup. |
| HTTP 404 on `/chat/completions` | `LKY_LLM_BASE_URL` points at the dashboard root. Use `http://localhost:20128/v1`. |
| HTTP 400 "Model is unavailable" | The model is listed but the upstream is down. Pick another free model; the configured fallback chain handles this automatically. |
| Empty response / truncated JSON | The model is a reasoning model and `LKY_LLM_MAX_TOKENS` is too low. Raise it to 4000 or more. |
| `400` mentioning `response_format` | The model rejects JSON-schema mode; the client retries once without it. The prompt already demands JSON, and the server verifies every quote. |
| `429` | The free tier is rate-limited. The fallback chain tries the next model; otherwise wait and retry. |
| Model selector is empty | `/api/models` failed. The chat still uses `LKY_LLM_MODEL`. Check the `error` field in the JSON response. |
| `Model 'x' is not in the free namespace` | A request tried to select a paid model. Use an `oc/` id, or configure it explicitly in `LKY_LLM_MODEL` if you accept the cost. |

---

## 6. Security notes

- The API key lives only in the backend environment. The browser talks to this
  app's own `/api/*` routes; it never receives the key or calls 9Router directly.
- The backend validates any per-request model id and rejects anything outside
  the free namespace.
- `.env`, `.env.local` and `backend/.env` are gitignored.
- Do not paste OAuth tokens or session cookies from 9Router into this project.
  The gateway key is the only credential the app needs.
