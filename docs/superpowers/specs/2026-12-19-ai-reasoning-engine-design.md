# Design: AI Kubernetes Troubleshooting Agent — Task 3 (AI Reasoning Engine)

Date: 2026-12-19
Status: awaiting approval
Scope: task 3 of 5 (AI reasoning layer only)

## Intent

Make the backend intelligent: after the Investigation Layer (Task 2) collects
Kubernetes evidence, an LLM reasons over it like a **Senior Kubernetes SRE**
and returns a structured diagnosis — root cause, explanation, suggested fix,
kubectl command, prevention advice, and a confidence score.

Full source spec: `prompts/03-prompt-ai-reasoning-engine.md`.

## Goals

- `POST /investigate` returns `{"status": "success", "diagnosis": {...}}`
  where `diagnosis` contains all six fields:
  `root_cause`, `explanation`, `fix`, `kubectl_command`, `prevention`,
  `confidence` (integer 0–100).
- Evidence collection (Task 2) runs first and feeds the prompt; the raw
  `investigation` payload is **no longer part of the HTTP response** (user
  decision: "keep it diagnosis for now") but remains the LLM's input.
- LLM calls go to **`https://token-plan-sgp.xiaomimimo.com/v1`**
  (user-provided OpenAI-compatible endpoint), path `/chat/completions`,
  authenticated with `OPENROUTER_API_KEY` from env — never hardcoded.
- Failures (timeout, 4xx/5xx, unparseable reply) surface as HTTP 502 with a
  clear message; the API never returns a half-formed diagnosis.
- **Latency budget (user decision 1a):** the whole LLM step fits inside
  ~120 s — one 60 s attempt, at most one retry, and the JSON-repair call
  only if budget remains. No unbounded retry ladder.
- **Empty/degraded evidence (user decision 2):**
  - All-healthy cluster → still call the LLM; the prompt instructs it to
    report "no issues detected" with high confidence (one code path, no
    special-case response).
  - Every investigation section errored (no cluster / kubectl missing) →
    HTTP 502 `no evidence collected`, **no LLM call** (avoids paying for a
    hallucinated root cause over an error payload).
- Existing behavior and tests keep passing (one intentional change: any test
  asserting the old response shape is updated to the `diagnosis` contract).

## Non-goals / anti-goals (task 3)

DO NOT implement: authentication, investigation history, realtime updates,
frontend changes, deployment changes, streaming responses.

Anti-goals: no overengineering (spec's own words), no three-stage LLM pipeline
(see Approaches), no InsForge runtime dependency, no Kubernetes SDK, no
changes to the five inspectors or the kubectl executor.

## Constraints

- Stack: HTTPX (already a dependency), Pydantic (already a dependency),
  Loguru, FastAPI — no new packages required.
- Env vars: existing `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` +
  new `OPENROUTER_BASE_URL` (default `https://token-plan-sgp.xiaomimimo.com/v1`
  so local runs and Compose work without extra setup).
- Python 3.12+, uv, beginner-friendly, production-style — matches Task 1/2.
- Secrets never logged or returned in error details.

## Approaches (decided)

1. **One LLM call, strict JSON contract (CHOSEN — "A")** — a single
   chat-completions call whose prompt demands a fixed JSON reply covering all
   six fields; a Pydantic model validates it. The spec's flow diagram shows
   one `LLM Reasoning` box and one atomic `diagnosis` object, and the spec
   says "do not overengineer."
   Rejected:
2. **Three staged calls (cause → fix → confidence) ("B")** — literal reading
   of the five-component list, but ~3× latency/cost, chained failure modes,
   contradicts the single-reasoning-box diagram. User considered it, then
   chose the spec-faithful option.
3. **Free-text reply + regex scraping ("C")** — no JSON contract; brittle
   parsing would break the API contract for no gain.

"Root Cause Analyzer", "Fix Recommendation Engine", and "Confidence Engine"
are therefore **modules inside one reasoning pass**: prompt sections that
elicit each output, plus validation/clamping of the reply — not separate API
calls.

## Structure (final)

```text
backend/app/ai/
├── __init__.py
├── prompt_builder.py    # system prompt (Senior Kubernetes SRE) + evidence JSON
├── llm_client.py        # HTTPX call to {base}/chat/completions, retries, timeout
└── diagnosis.py         # Pydantic Diagnosis model; parse + validate + clamp
backend/app/core/config.py   # + openrouter_base_url setting
backend/app/api/investigate.py  # collect → prompt → LLM → validate → respond
backend/tests/test_ai.py     # new: prompt shape, parsing, mocked-LLM endpoint test
```

### Prompt Builder

- System prompt: "You are a Senior Kubernetes SRE…" with instructions to
  correlate evidence (never just summarize logs), be concrete and
  Kubernetes-specific, avoid generic advice, and reply with **JSON only**.
- User content: the full investigation payload (pods, logs, events,
  deployments, network) serialized as JSON.
- Required reply schema (stated in the prompt, enforced in code):

```json
{
  "root_cause": "...",
  "explanation": "...",
  "fix": "...",
  "kubectl_command": "...",
  "prevention": "...",
  "confidence": 0
}
```

- Deterministic structure: fixed instructions, fixed field order, no
  temperature-style variation requirements beyond what the API default gives.

### LLM Client

- HTTPX `POST {OPENROUTER_BASE_URL}/chat/completions`, JSON body with
  `model` from `OPENROUTER_MODEL`, `messages` from the prompt builder.
- Timeout: 60 s per attempt.
- Budget: ~120 s total for the LLM step — one attempt, **at most one retry**
  on 429/5xx/timeout with short backoff (no retry on other 4xx); the
  JSON-repair call runs only if budget remains.
- Logs method, status, latency — never the key or full prompt.
- Returns the assistant message text; raises a typed `LLMError` on failure.
- Before calling: if every section of the investigation payload is an
  `error`, raise immediately (→ endpoint 502, no LLM call).

### Diagnosis (parse + validate)

- Pydantic model: five strings + `confidence: int` clamped to 0–100.
- Parse the reply as JSON (tolerating code fences around it); on failure,
  **one repair attempt**: re-ask the model to fix its JSON, then give up.
- On give-up: raise → endpoint returns 502 with a short reason.

### FastAPI integration

```text
POST /investigate
  → run_investigation()            (Task 2, unchanged)
  → build_prompt(evidence)
  → call_llm(prompt)
  → parse_diagnosis(reply)
  → {"status": "success", "diagnosis": {...}}
```

- LLM/parse failures → HTTP 502, `detail` = short safe message, logged
  server-side with the full cause.
- Existing `run_investigation` and all inspectors untouched.

## Environment / secrets

- `OPENROUTER_API_KEY` — already in `backend/.env.example`; must be filled in
  `backend/.env` for live testing (provisioning is the user's step, e.g.
  from the InsForge dashboard Model Gateway or the provider they got the
  token-plan URL from).
- `OPENROUTER_MODEL` — **user decision: `mimo-v2.6-flash`**, used as the
  default value in `config.py` and `.env.example` (not a secret).
- `OPENROUTER_BASE_URL` — new; default in `config.py` to
  `https://token-plan-sgp.xiaomimimo.com/v1`, overridable via env.
- Add the new key to `backend/.env.example` and pass it through
  `docker-compose.yml` like the other two.

## Testing

- Unit: prompt contains system role + evidence keys + JSON-only instruction;
  parser accepts fenced/unfenced JSON, clamps confidence, rejects missing
  fields; retry logic (mocked transport) retries 5xx/429, not 400; the
  all-sections-errored payload short-circuits without an HTTP call.
- Endpoint: `POST /investigate` with mocked `call_llm` returns the
  `diagnosis` contract; mocked LLM failure returns 502; all-healthy payload
  still reaches the LLM (assert prompt path taken).
- Regression: existing 10 tests keep passing (update any that assert the old
  response body — expected and intentional).
- **No live end-to-end LLM call this task (user decision)** — acceptance is
  mocked-transport tests; the real call against
  `https://token-plan-sgp.xiaomimimo.com/v1` with `mimo-v2.6-flash` happens
  later once `backend/.env` has a key.

## What's left to the builder

Exact prompt wording, retry/backoff constants, JSON-fence tolerance details,
and the implementation plan sequence — settled at plan time
(`superpowers:writing-plans`) within the decisions above.
