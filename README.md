# AI Kubernetes Agent

> Troubleshoot Kubernetes with AI — click **Investigate Cluster**, get a Senior-SRE-grade diagnosis.

[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=next.js&logoColor=white)](https://nextjs.org/)
[![Tests](https://img.shields.io/badge/tests-47%20passing-brightgreen)](backend/tests)

An on-demand Kubernetes troubleshooting system: a FastAPI backend collects cluster evidence via **kubectl**, one budgeted **LLM call** reasons over it like a Senior Kubernetes SRE, and you receive a structured diagnosis — root cause, explanation, suggested fix, kubectl commands, prevention tips, and a confidence score — with **realtime progress** and **investigation history** powered by self-hosted [InsForge](https://github.com/InsForge/InsForge).

![Dashboard with diagnosis and history](docs/assets/dashboard.png)

## Features

- **Evidence collection** — pods, logs, events, deployments, networking via kubectl (no Kubernetes SDK)
- **AI diagnosis** — six structured fields with confidence scoring and archived evidence snapshots
- **Realtime progress** — 7-step investigation ticker over websocket
- **Searchable history** — click any past run to reload its full diagnosis
- **Auth** — email/password, email-code login (passwordless), password reset, signup verification
- **Profile** — name and optional avatar
- **Themes** — Light / Dark / Eye-care (amber night-shift mode)
- **Multi-cluster** — pick any context from your kubeconfig

![Diagnosis card](docs/assets/diagnosis-card.png)

## Architecture

```text
Frontend (:3000)  →  FastAPI (:8000)  →  kubectl  →  Kubernetes cluster
                          │
                          ├── LLM (OpenAI-compatible endpoint)
                          └── InsForge (:7130)  →  PostgreSQL (:5432)
                               auth · history · realtime · avatars
```

## Quickstart

```bash
git clone https://github.com/sainathac/ai-kubernetes-agent.git
cd ai-kubernetes-agent

# Configure secrets (see .env.example files for the structure)
#   backend/.env        — LLM + InsForge keys
#   frontend/.env.local — NEXT_PUBLIC_* values
#   root .env           — Compose pass-through variables

# Start InsForge (auth/DB) — see SPEC.md for details
# Start your Kubernetes cluster (e.g. kind)

docker compose up --build
open http://localhost:3000
```

Full startup sequence, database access, and test-failure recipes: **[SPEC.md](SPEC.md)**.

### Example response

```json
{
  "status": "success",
  "diagnosis": {
    "root_cause": "Container exited immediately with exit code 1...",
    "explanation": "Correlating the evidence: Error status + zero log lines...",
    "fix": "kubectl describe pod <pod> && kubectl logs <pod> --previous",
    "kubectl_command": "kubectl get pods -o wide",
    "prevention": "Validate pod specs with kubectl apply --dry-run=server...",
    "confidence": 70
  }
}
```

## Tech stack

| Layer | Choice |
|---|---|
| Backend | FastAPI · Python 3.12 · uv · HTTPX · Loguru |
| Frontend | Next.js 16 · React 19 · TypeScript · Tailwind CSS 4 |
| Data & auth | Self-hosted InsForge (PostgreSQL, auth, realtime, storage) |
| Cluster access | kubectl (subprocess) · kind |
| Infrastructure | Docker Compose |

## Project structure

```text
backend/     FastAPI orchestrator
  app/kubernetes/   kubectl executor + 5 evidence inspectors
  app/ai/           prompt builder, LLM client, diagnosis parser
  app/services/     InsForge client (auth + history writes)
frontend/    Next.js dashboard, auth flows, profile
migrations/  InsForge schema (investigations table + realtime trigger)
prompts/     Task specifications 01–05 (the product spec series)
docs/        Design specs, plans, screenshots
SPEC.md      Operations runbook: startup, databases, test recipes
```

## Testing

```bash
cd backend && uv run pytest    # 47 tests
```

Test-failure scenarios for the cluster (CrashLoop, ImagePull, OOM, selector mismatch) are documented in [SPEC.md](SPEC.md).

## Configuration

All secrets are environment-only — see `backend/.env.example`, `frontend/.env.example`, and the root `.env.example` notes in [SPEC.md](SPEC.md). Never commit `.env` files.

## Contributing

Contributions welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

## Maintainers

[@sainathac](https://github.com/sainathac)
