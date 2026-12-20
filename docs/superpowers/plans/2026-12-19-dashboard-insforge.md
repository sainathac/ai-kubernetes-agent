# Dashboard + InsForge Integration Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans. Steps use checkbox syntax.

**Goal:** Login-protected dashboard with realtime investigation progress, diagnosis card, and history — InsForge for auth/realtime/history only.

**Architecture:** Frontend creates an `investigations` row (status=running) via @insforge/sdk, subscribes to `investigation:{id}`, then calls `POST /investigate` with the id + bearer token. FastAPI verifies the token, runs the existing investigation with an added progress callback that PATCHes the row; a Postgres trigger publishes `progress` events over InsForge realtime; final PATCH carries the diagnosis. History = the same table, recent rows for the current user.

**Tech Stack:** Next.js 16 (client components), @insforge/sdk, Tailwind 4, React Query, axios (frontend); FastAPI + httpx (backend, no new deps); InsForge migrations for table/RLS/trigger/channel.

**Spec:** `prompts/04-prompt-dashboard-and-api.md` (user-pasted; no separate design doc per standing instruction)

## Global Constraints

- DO NOT change investigation logic or AI flow — only add an optional progress callback (default no-op) and optional `investigation_id`/auth params.
- InsForge used ONLY for auth, realtime, history.
- No charts, no complex state management, minimal professional UI.
- Existing 32 backend tests must keep passing; new behavior gets new tests.
- Next.js 16 breaking changes: read `frontend/node_modules/next/dist/docs/` before writing frontend code (AGENTS.md).
- Secrets (InsForge keys) in env only; anon key frontend, service key backend.

## Review Focus

1. **Unauthenticated /investigate** — must 401 without valid bearer; test with missing and garbage tokens (mocked verifier).
2. **Progress callback failure must not kill investigation** — InsForge down → investigation still returns diagnosis; test callback raising.
3. **RLS** — user A must not read user B's history; migration includes owner-only SELECT/INSERT policies; verify via access-control reference.
4. **Realtime channel auth** — `investigation:%` pattern enabled + subscribe restricted to owner; wrong-user subscribe rejected (migration RLS on realtime.channels).
5. **Frontend failure states** — loading, API failure, timeout on POST /investigate; component tests or build-time checks.

---

### Task 1: InsForge project + schema migration
- Link/create project (`.insforge/project.json`), fetch ANON_KEY + service API key into backend/.env + frontend/.env.local.
- Migration: `investigations` table (id uuid pk default gen_random_uuid(), user_id uuid not null, created_at timestamptz default now(), status text, progress_step text, root_cause, explanation, fix, kubectl_command, prevention, namespace, confidence int, error text), RLS owner-only, channel pattern `investigation:%`, trigger on UPDATE → `realtime.publish('investigation:'||id, 'progress', to_jsonb(NEW))`.
- Verify: `npx @insforge/cli db migrations list` shows it applied.

### Task 2: Backend InsForge client + auth + progress
- Create `backend/app/services/insforge.py`: `verify_token(token) -> user_id|None` (GET /api/auth/profiles/current), `patch_investigation(id, fields)` (PATCH /api/database/records/investigations, service key). httpx, timeouts, never raise into investigation flow.
- `run_investigation(on_step=None)` — call `on_step("Checking Pods")` etc. around existing steps; default None = current behavior.
- `POST /investigate` accepts optional body `{investigation_id}` + `Authorization` header; 401 if token invalid; progress callback PATCHes row; final PATCH writes diagnosis (status=success, namespace from first problematic pod, confidence) or status=failed+error.
- Tests: token missing/invalid → 401 (mock verify); valid → 200 (mock both); callback exception swallowed; progress steps recorded (mock patch).

### Task 3: Frontend auth + dashboard shell
- Read Next 16 docs (routing, client components, env). Install @insforge/sdk.
- `lib/insforge.ts` client; `.env.local` with NEXT_PUBLIC_INSFORGE_URL/ANON_KEY.
- Sign-in/sign-up page (email+password); auth-gated dashboard layout (redirect to sign-in when no session).
- Verify: `npm run build` passes.

### Task 4: Dashboard CTA + realtime progress + diagnosis card
- Investigate button → insert row → subscribe `investigation:{id}` → POST /investigate with bearer → show 7-step progress from realtime events → render Root Cause Card (root cause, explanation, fix, kubectl command, confidence) from response.
- Loading/error/timeout states (axios timeout 180s).
- Verify: `npm run build`.

### Task 5: History
- Recent investigations (own rows, status=success, limit 10) via SDK select; simple table: root cause, namespace, confidence, timestamp.
- Verify: `npm run build` + backend full suite green.

### Task 6: Final verification
- `uv run pytest -q` all green; `docker compose config -q`; frontend `npm run build`; grep secrets.
