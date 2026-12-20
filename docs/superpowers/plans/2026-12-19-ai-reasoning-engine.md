# AI Reasoning Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the AI reasoning layer so `POST /investigate` returns a six-field SRE diagnosis from one LLM call.

**Architecture:** Evidence from the existing Task-2 investigation flows into a deterministic prompt → single HTTPX chat-completions call (budgeted ≤120s, ≤1 retry, optional JSON-repair) → Pydantic-validated `diagnosis` → JSON response. All-healthy still calls the LLM; an all-errored payload short-circuits to 502 without an LLM call.

**Tech Stack:** FastAPI, HTTPX, Pydantic, Loguru — no new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-19-ai-reasoning-engine-design.md` (and `prompts/03-prompt-ai-reasoning-engine.md`)

## Global Constraints

- No new package dependencies (HTTPX, Pydantic, Loguru already present).
- LLM base URL default `https://token-plan-sgp.xiaomimimo.com/v1`; model default `mimo-v2.6-flash`; both overridable via env `OPENROUTER_BASE_URL` / `OPENROUTER_MODEL`; key only from `OPENROUTER_API_KEY` — never hardcoded, never logged.
- LLM step budget: 60s per attempt, ≤1 retry (429/5xx/timeout only), repair call only if total ≤120s.
- Response shape: `{"status": "success", "diagnosis": {root_cause, explanation, fix, kubectl_command, prevention, confidence:int 0-100}}`.
- LLM/parse failure → HTTP 502 with short safe `detail`; no half-formed diagnosis.
- All investigation sections errored → 502 "no evidence collected", no LLM call.
- Do not modify inspectors, kubectl executor, or `run_investigation`.
- Existing tests must pass (updating the one that asserts the old response body is authorized).
- Repo root is NOT a git repo — skip commit steps.

## Review Focus

1. **Secret leakage in logs/errors** — key must never appear in loguru output or HTTP 502 detail; test: `call_llm` failure path with fake key, assert key not in captured log/exception text.
2. **Timeout budget overrun** — a hanging endpoint could block ~3min; test: budget check refuses a second attempt when <60s remains (mocked clock or injected deadline).
3. **Malformed LLM replies** — model returns prose/fences/partial JSON; test: `parse_diagnosis` accepts fenced JSON, rejects missing fields, clamps confidence 150→100 and -5→0.
4. **4xx retry storm** — retrying a 400 (bad request) wastes budget; test: mocked transport returns 400 → exactly one HTTP attempt, raises `LLMError`.
5. **All-healthy vs all-error branch** — easy to invert; test: healthy payload reaches LLM (mock called), all-error payload → 502 and mock NOT called.

---

### Task 1: Config + env wiring

**Files:**
- Modify: `backend/app/core/config.py`
- Modify: `backend/.env.example`
- Modify: `docker-compose.yml`

**Interfaces:**
- Produces: `settings.openrouter_base_url: str`, `settings.openrouter_model: str` (defaults: `https://token-plan-sgp.xiaomimimo.com/v1`, `mimo-v2.6-flash`)

- [ ] **Step 1:** Add `openrouter_base_url: str = "https://token-plan-sgp.xiaomimimo.com/v1"` and change `openrouter_model: str = ""` default to `openrouter_model: str = "mimo-v2.6-flash"` in `Settings`.
- [ ] **Step 2:** Add `OPENROUTER_BASE_URL=` and set `OPENROUTER_MODEL=mimo-v2.6-flash` in `backend/.env.example`; add `OPENROUTER_BASE_URL: ${OPENROUTER_BASE_URL:-https://token-plan-sgp.xiaomimimo.com/v1}` and `OPENROUTER_MODEL: ${OPENROUTER_MODEL:-mimo-v2.6-flash}` to `docker-compose.yml` backend environment.
- [ ] **Step 3:** Run `cd backend && uv run pytest -q` → 10 passed.

### Task 2: Prompt Builder

**Files:**
- Create: `backend/app/ai/__init__.py` (empty)
- Create: `backend/app/ai/prompt_builder.py`
- Test: `backend/tests/test_ai.py`

**Interfaces:**
- Produces: `build_prompt(evidence: dict) -> list[dict]` (OpenAI-style messages: system + user), `build_repair_prompt() -> list[dict]`

- [ ] **Step 1:** In `tests/test_ai.py`, write failing tests: `build_prompt` returns 2 messages; system message contains "Senior Kubernetes SRE" and "JSON"; user message serializes evidence and contains `"pods"`, `"events"`, `"deployments"`, `"network"`; `build_repair_prompt()` returns messages containing "JSON".
- [ ] **Step 2:** Run `uv run pytest tests/test_ai.py -v` → FAIL (module missing).
- [ ] **Step 3:** Implement `prompt_builder.py`: system prompt = Senior Kubernetes SRE persona, correlate evidence (never just summarize), practical/beginner-friendly/Kubernetes-specific fixes, reply JSON only with keys `root_cause, explanation, fix, kubectl_command, prevention, confidence (0-100)`, plus a "no issues detected" instruction when evidence shows a healthy cluster. User content = `json.dumps(evidence)`.
- [ ] **Step 4:** Run tests → PASS.

### Task 3: LLM Client

**Files:**
- Create: `backend/app/ai/llm_client.py`
- Test: append to `backend/tests/test_ai.py`

**Interfaces:**
- Consumes: `settings.openrouter_api_key/openrouter_model/openrouter_base_url`
- Produces: `class LLMError(Exception)`, `call_llm(messages: list[dict], *, deadline: monotonic_seconds) -> str` (returns assistant text; raises `LLMError`)

- [ ] **Step 1:** Failing tests (mock `httpx.Client.post` via `httpx.MockTransport` or monkeypatch): success returns content; 500 then 200 → retries once and succeeds (2 posts); 400 → 1 post only, raises `LLMError`; no key set → raises `LLMError` immediately (0 posts); `LLMError` message and loguru capture do not contain the key value.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement: POST `{base}/chat/completions`, body `{model, messages}`, 60s per-attempt timeout clamped to remaining `deadline`, retry once on 429/5xx/timeout if `monotonic() + 60 <= deadline`, log method/status/latency only, wrap all failures in `LLMError` with safe messages.
- [ ] **Step 4:** Run tests → PASS.

### Task 4: Diagnosis parser

**Files:**
- Create: `backend/app/ai/diagnosis.py`
- Test: append to `backend/tests/test_ai.py`

**Interfaces:**
- Produces: `class Diagnosis(BaseModel)`: `root_cause: str`, `explanation: str`, `fix: str`, `kubectl_command: str`, `prevention: str`, `confidence: int`; `parse_diagnosis(text: str) -> Diagnosis` (raises `ValueError` on unusable input); confidence clamped 0–100

- [ ] **Step 1:** Failing tests: plain JSON parses; triple-fenced JSON parses; missing `fix` raises `ValueError`; `confidence: 150` → 100, `-5` → 0; prose with no JSON raises `ValueError`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement: strip ``` fences if present, `json.loads`, construct model with clamped confidence (use Pydantic field validator).
- [ ] **Step 4:** Run tests → PASS.

### Task 5: Endpoint integration

**Files:**
- Modify: `backend/app/api/investigate.py`
- Test: append to `backend/tests/test_ai.py`

**Interfaces:**
- Consumes: `run_investigation()`, `build_prompt`, `build_repair_prompt`, `call_llm`, `parse_diagnosis`, `LLMError`
- Produces: `POST /investigate` → `{"status": "success", "diagnosis": {...}}` or 502

- [ ] **Step 1:** Failing endpoint tests (monkeypatch `app.api.investigate.call_llm`): (a) mocked LLM returns valid JSON → 200 with all six diagnosis keys and `status == "success"`, no `investigation` key; (b) all sections `{"error": ...}` → 502, `call_llm` mock not called; (c) `call_llm` raises `LLMError` → 502; (d) parse failure then repair: first `call_llm` returns garbage, second returns valid JSON (within budget) → 200.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement flow in `investigate()`: run investigation → if every value is a dict containing only `error` (or empty payload), raise 502 "no evidence collected" → `deadline = monotonic() + 120` → `call_llm(build_prompt(evidence), deadline=deadline)` → try `parse_diagnosis`; on `ValueError` and budget remains, one `call_llm(build_repair_prompt(), deadline=deadline)` → parse again → else 502. Catch `LLMError`/`ValueError` → 502 with safe detail, log full cause.
- [ ] **Step 4:** Run `uv run pytest -q` → all pass (update the old response-shape assertion if present).

### Task 6: Final verification

- [ ] **Step 1:** `cd backend && uv run pytest -q` → all green (old 10 + new).
- [ ] **Step 2:** `docker compose config -q` → valid compose.
- [ ] **Step 3:** Grep `backend/app` for `sk-or` / hardcoded key strings → none.
