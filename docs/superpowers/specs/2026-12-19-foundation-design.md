# Design: AI Kubernetes Troubleshooting Agent — Task 1 (Project Foundation)

Date: 2026-12-19
Status: awaiting approval
Scope: task 1 of 5 (foundation only)

## Intent

Stand up the monorepo foundation for an on-demand AI Kubernetes troubleshooting
system: a FastAPI backend (orchestrator), a Next.js frontend, and Docker Compose
wiring, with placeholder module directories where later tasks will add
Kubernetes investigation and AI reasoning.

This is NOT a Kubernetes controller/operator. The system is triggered on demand
("Investigate Cluster" → API → investigate → reason → diagnose → display).

Full source spec: `prompts/01-prompt-project-setup.md`.

## Goals

- `docker compose up --build` works from the repo root and serves:
  - `http://localhost:3000` — frontend homepage
  - `http://localhost:8000/health` — `{"status": "healthy", "service": "ai-kubernetes-agent"}`
- Backend: FastAPI app with CORS, Loguru logging, env loading, and placeholder
  package dirs (`api/ core/ kubernetes/ ai/ services/ models/`).
- Frontend: minimal homepage with the exact copy from the spec (title, tagline,
  `[ Investigate Cluster ]` button, `System Status: Ready`), plus placeholder dirs
  (`components/ services/ hooks/ types/`).
- Env files exist with the spec's keys, empty/defaulted for this task.
- Beginner-friendly, production-style code; modular and simple.

## Non-goals / anti-goals (task 1)

DO NOT implement: kubectl logic, AI reasoning, OpenRouter calls, InsForge
integration, authentication, realtime updates. The button and endpoint do
nothing beyond being present (button may be inert/disabled or log only).

Anti-goals: no speculative abstractions, no unused "flexibility", no breaking of
existing files (`.claude/skills/`, `.mcp.json` at root must survive untouched),
nothing beyond what this task needs — later tasks extend, not rewrite.

## Constraints

- Monorepo root = the workspace root (flat), user's explicit choice:
  `/Users/sai/Documents/AI Devops - Kubernetes AI Trouble Shooting Agent/`
  containing `backend/ frontend/ docs/ prompts/ docker-compose.yml README.md`.
- Backend: FastAPI, Python 3.12+, Uvicorn, Pydantic, Loguru, HTTPX.
- Frontend: Next.js, TypeScript, Tailwind CSS, Axios, React Query.
- Infrastructure: Docker + Docker Compose (backend → 8000, frontend → 3000).
- Backend env: `OPENROUTER_API_KEY=`, `OPENROUTER_MODEL=`, `KUBECONFIG_PATH=`
  (all empty this task; the single OpenRouter key arrives with the AI task).
- Frontend env: `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`.
- Standing machine defaults: **uv** for Python deps (local and in Dockerfile),
  **Node 26 + npm** for the frontend (local and Docker base image if available).
- LLM access later goes through OpenRouter via InsForge Model Gateway — not in
  this task; recorded so task wiring matches.

## Approaches (decided)

1. **Flat root (CHOSEN)** — workspace root is the repo root; `backend/`,
   `frontend/`, etc. sit directly in the workspace. User picked this: the
   workspace is already the project's named home, no extra nesting, git and
   compose work at the top level. Rejected: nested `ai-kubernetes-agent/`
   subfolder (spec diagram literalism) — adds a level with no benefit; the
   workspace may later hold task siblings as separate concerns, not sub-repos.
2. **Frontend scaffold method (my call)** — use `create-next-app` (TypeScript,
   Tailwind, App Router, npm) for a standard, beginner-recognizable base, then
   add the spec's placeholder dirs. Rejected: fully hand-rolled Next.js — more
   boilerplate to get right for no gain, less familiar to beginners.
3. **Backend env/config (my call)** — `pydantic-settings` for env loading
   (Pydantic already in the stack; one idiomatic mechanism), Loguru for
   logging, CORS via FastAPI middleware allowing `http://localhost:3000`.
4. **Docker (my call)** — two Dockerfiles: backend `python:3.12-slim` + uv
   (layer-cache deps first), frontend multi-stage node image → standalone Next
   output. Compose builds both, wires ports and the frontend's
   `NEXT_PUBLIC_API_BASE_URL`. Exact image tags confirmed at plan time.

## Structure (final)

```text
<workspace root>/
├── backend/
│   ├── app/            # main.py, api/, core/, kubernetes/, ai/, services/, models/
│   ├── pyproject.toml  # uv-managed
│   ├── .env.example
│   └── Dockerfile
├── frontend/           # create-next-app + components/ services/ hooks/ types/
│   ├── .env.example
│   └── Dockerfile
├── docs/superpowers/specs/   # this file
├── prompts/01-prompt-project-setup.md
├── docker-compose.yml
└── README.md           # quickstart: compose up, URLs, layout, env vars
```

Placeholder rule: every not-yet-built function is an explicit stub (e.g.
`def inspect_pods(): pass`) with a one-line docstring saying which task fills it.

## What's left to the builder

Exact file contents, package versions, Dockerfile details, README wording, and
the implementation plan sequence — all settled at plan time
(`superpowers:writing-plans`) within the decisions above.

## Environment context (already provisioned)

- Docker Desktop running; docker CLI on PATH.
- kind cluster `kubs-troubleshoot-cluster` Ready (K8s v1.37.0) — unused this
  task; later tasks point `KUBECONFIG_PATH` at it.
- InsForge self-hosted at localhost:7130 + MCP config at root `.mcp.json` —
  unused this task.
