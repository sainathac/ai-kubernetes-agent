# Task 5: Integration, Reliability & Failure Testing Plan

> **For agentic workers:** Use superpowers:executing-plans. Checkbox steps.

**Goal:** Cluster picker from kubeconfig, friendly reliability errors, loading/empty states, and validation against 4 real Kubernetes failure scenarios.

**Architecture:** `GET /clusters` lists kubeconfig contexts (via `kubectl config … -o json`, no YAML dep); `POST /investigate` accepts optional `context`, threaded through inspectors to `kubectl --context`. Entrypoint rewrites servers: `kind-*` clusters → control-plane DNS (existing path); other `127.0.0.1` servers → `host.docker.internal` + `tls-server-name: localhost` (verified reachable from container; kind cert SANs include localhost). Frontend: cluster dropdown, loading copy, healthy-state message, friendly error rendering.

**Spec:** `prompts/05-prompt-integration-testing-deployment.md`

## Global Constraints
- Existing 38 backend tests keep passing; new behavior → new tests.
- Beginner-friendly, no overengineering; no new Python deps (kubectl JSON output instead of YAML parsing).
- Auth on new endpoint (same bearer as /investigate).
- DO NOT break the working single-cluster flow (kind default context when none selected).
- No git commits (repo has no git).

## Review Focus
1. **Context threading** — every inspector uses the selected context; test: mocked run_kubectl receives `--context` for each section.
2. **Unauthenticated /clusters** — 401 without token.
3. **Unknown/invalid context** — friendly 502, not stack trace.
4. **All sections errored → friendly message** — "Unable to connect to Kubernetes cluster…" with bullets, not raw kubectl stderr dump.
5. **Healthy-cluster UX** — diagnosis "No issues detected" renders the healthy-state message, not an empty card.

---

### Task A: Backend cluster list + context threading (TDD)
- `GET /clusters` (auth) → `{"clusters":[{"name","server","is_current"}], "current": ...}` from `kubectl config get-contexts -o json` + `current-context`.
- `InvestigateRequest.context: Optional[str]`; thread `context` → `run_investigation(context=)` → inspectors → `run_kubectl(args, context=None)` appends `--context <name>`.
- Entrypoint: generalize rewrite (kind-* → `<name>-control-plane:6443` using existing KUBE_API_SERVER only for current design; others → host.docker.internal + tls-server-name). Keep default path working when no context passed.
- Tests: 401 on /clusters; context reaches run_kubectl; no-context unchanged.

### Task B: Friendly reliability errors
- All-sections-errored → 502 detail: "Unable to connect to Kubernetes cluster.\n\nPlease verify:\n- kubeconfig path\n- cluster access\n- kubectl permissions" (spec copy).
- LLM/auth errors already friendly — keep.
- Tests: updated all-error assertion.

### Task C: Frontend picker + states (delegated)
- Cluster dropdown from GET /clusters (auth), pass `context` in POST body.
- Loading: "Investigating Kubernetes Cluster..." + step list (exists).
- Healthy diagnosis → "No critical Kubernetes issues detected. Cluster appears healthy." message block.
- Error alert renders friendly detail (multiline).
- `npm run build` green.

### Task D: Real failure scenarios (live, kind cluster)
1. CrashLoopBackOff (missing env) → expect root_cause env-related
2. ImagePullBackOff (bad tag) → expect image-related
3. OOMKilled (low memory) → expect memory-limit-related
4. Service selector mismatch → expect selector-related
- Apply → POST /investigate (real LLM) → assert diagnosis mentions expected theme → delete manifests.
- Also: healthy-run returns the healthy message path.

### Task E: Final verification
- `uv run pytest -q` all green; `docker compose config -q`; frontend build; compose up; smoke GET /clusters + one live investigate.
