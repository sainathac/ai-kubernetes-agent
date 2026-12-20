# AI Kubernetes Agent — Project Spec & Operations Note

> Living reference: architecture, links, databases, startup commands, and test recipes.
> Last updated: 2026-12-20. Secrets live in env files — never in this note.

## What this is

On-demand AI Kubernetes troubleshooting product. User logs in → clicks **Investigate Cluster** →
FastAPI collects cluster evidence via kubectl → one budgeted LLM call reasons like a Senior SRE →
six-field diagnosis (root cause, explanation, fix, kubectl command, prevention, confidence) →
stored with full evidence snapshot → realtime progress + history via self-hosted InsForge.

**Not** a Kubernetes controller/operator. All services run locally in Docker.

```text
Frontend (:3000) → FastAPI (:8000) → kubectl → kind cluster
                        ↓                  ↓
                  LLM (MiMo endpoint)   InsForge (:7130) ← auth, history, realtime, avatars
                        ↓
                  diagnosis + evidence → Postgres (:5432)
```

## Important links

### Local (the app)
| What | URL |
|---|---|
| Frontend (dashboard) | http://localhost:3000 |
| Sign-in / sign-up / forgot-password / OTP | http://localhost:3000/sign-in |
| Profile (name + avatar) | http://localhost:3000/profile |
| Backend health | http://localhost:8000/health |
| Backend API docs (OpenAPI) | http://localhost:8000/docs |
| InsForge dashboard (admin) | http://localhost:7130/dashboard |
| InsForge public auth config | http://localhost:7130/api/auth/public-config |

Admin login for the InsForge dashboard: `ROOT_ADMIN_USERNAME` / `ROOT_ADMIN_PASSWORD` in `~/insforge/.env`.

### Test accounts
| Email | Password |
|---|---|
| `smoke-test@example.com` | *(local test password — set your own when recreating)* |
| `fe-test-20261219@example.com` | `testpass12345` |

### Documentation
| What | Where |
|---|---|
| Task prompts (the spec series) | `prompts/01…05-*.md` |
| Design specs | `docs/superpowers/specs/*.md` |
| Implementation plans | `docs/superpowers/plans/*.md` |
| InsForge skills (SDK/CLI usage) | `.claude/skills/insforge*/` |
| InsForge API specs (local) | `~/insforge/openapi/*.yaml` |
| InsForge docs (local) | `~/insforge/docs/` |
| Next.js 16 docs — **read before frontend work** | `frontend/node_modules/next/dist/docs/` |
| Frontend AGENTS.md (breaking-changes warning) | `frontend/AGENTS.md` |
| Session work ledger | `.superpowers/sdd/2026-12-19-ai-reasoning-engine/progress.md` |

### External (the only things that leave your machine)
| What | URL |
|---|---|
| LLM endpoint (model `mimo-v2.6-flash`) | `https://token-plan-sgp.xiaomimimo.com/v1` |
| SMTP relay (Brevo) | `smtp-relay.brevo.com:587` |

## Stack & ports

| Service | Port | Notes |
|---|---|---|
| Next.js frontend | 3000 | Docker, standalone build |
| FastAPI backend | 8000 | Docker, has kubectl v1.37 baked in |
| InsForge app | 7130 (public), 7131 (auth) | self-hosted, **never use InsForge cloud** |
| PostgREST | 5430 | internal to stack |
| PostgreSQL | 5432 (127.0.0.1 only) | Beekeeper/TablePlus connect here |
| Deno (edge functions) | 7133 | unused |
| kind cluster | — | `kubs-troubleshoot-cluster`, joined via external `kind` network |

Stacks: project = `docker-compose.yml` (repo root); InsForge = `~/insforge` (`COMPOSE_FILE=deploy/docker-compose/docker-compose.yml`).

## Environment & secrets (pointers only)

| File | Holds |
|---|---|
| `.env` (repo root) | Compose pass-through: `INSFORGE_API_KEY`, `NEXT_PUBLIC_INSFORGE_ANON_KEY`, `OPENROUTER_*` — **compose reads THIS, not backend/.env** |
| `backend/.env` | Backend runtime keys (`OPENROUTER_API_KEY`, `INSFORGE_API_KEY`, …) — not copied into images |
| `frontend/.env.local` | `NEXT_PUBLIC_*` (InsForge URL/anon key, API base) |
| `~/insforge/.env` | InsForge stack secrets: `ACCESS_API_KEY`, `ACCESS_ANON_KEY`, `POSTGRES_PASSWORD`, admin creds |
| `.insforge/project.json` | Local project link (contains service `ik_` key) |

Key values: `grep <VARNAME> <file>` — never commit or paste them.

## Databases

**Everything lives in the self-hosted InsForge Postgres** (`insforge-postgres-1`, db `insforge`):

| Schema.table | What |
|---|---|
| `public.investigations` | **Our data**: diagnosis fields + `evidence` jsonb snapshot + status/progress. RLS owner-only |
| `auth.users` | Accounts: hashed passwords, `profile` JSONB (name/avatar), `email_verified` |
| `auth.email_otps` | Pending verification/reset codes |
| `storage.objects` / `buckets` | Avatars (`avatars` bucket, public read, owner-write RLS) |
| `realtime.channels` / `messages` | `investigation:%` progress channel + broadcast history |
| `system.migrations` | Our migration `20261219094134_create-investigations` recorded here |
| platform tables (`payments.*`, `functions.*`, …) | InsForge internals — ignore, never modify |

**Ways to view data:**
```bash
# Interactive SQL
docker exec -it insforge-postgres-1 psql -U postgres -d insforge

# One-shot
docker exec insforge-postgres-1 psql -U postgres -d insforge -c \
  "SELECT left(root_cause,60), confidence, status, created_at FROM public.investigations ORDER BY created_at DESC;"

# Full evidence snapshot of latest run
docker exec insforge-postgres-1 psql -U postgres -d insforge -t -c \
  "SELECT jsonb_pretty(evidence) FROM public.investigations ORDER BY created_at DESC LIMIT 1;"
```
GUI: **Beekeeper Studio** → `127.0.0.1:5432`, db `insforge`, user `postgres`, password = `POSTGRES_PASSWORD` in `~/insforge/.env`, SSL off.

**Gotcha:** after raw `psql` DDL on app tables → run `NOTIFY pgrst, 'reload schema';` or the records API returns `PGRST204` (stale schema cache).

## Startup — commands before starting

```bash
# 1. InsForge stack (auth/DB/realtime must be up first)
cd ~/insforge && docker compose up -d
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:7130/api/auth/public-config   # expect 200

# 2. kind cluster (for investigations)
kubectl cluster-info   # or: kind create cluster --name kubs-troubleshoot-cluster

# 3. App
cd "/Users/sai/Documents/AI Devops projects/AI Devops - Kubernetes AI Trouble Shooting Agent"
docker compose up --build -d

# 4. Verify
curl -s http://localhost:8000/health          # {"status":"healthy",...}
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:3000/   # 200
```

Local dev without Docker:
```bash
# backend
cd backend && uv sync && uv run uvicorn app.main:app --reload --port 8000
# tests (44+ must pass)
cd backend && uv run pytest -q
# frontend (note: CORS allows only :3000 — dev server lands on :3001+ and gets blocked)
cd frontend && npm install && npm run dev
```

**If the InsForge container crash-loops** with `getaddrinfo ENOTFOUND postgres`: the postgres
container exited — `cd ~/insforge && docker compose up -d` (data is in the `insforge_postgres-data`
volume; safe).

## Auth / email (configured)

- **SMTP**: Brevo via `smtp-relay.brevo.com:587` — configured through InsForge API (handshake-verified).
  Sender: `dume79886@gmail.com` ("AI Kubernetes Agent"). Codes may land in **spam** until the
  sender is verified in Brevo → Settings → Senders & Domains.
- **First-signup email verification**: ON (6-digit code method).
- **Live flows** on `/sign-in`: password sign-in, sign-up + verification code, **forgot password**
  (reset code), **passwordless login** (email OTP).
- Email rate limit: 60s between sends per recipient (InsForge default).
- Manage SMTP/config: InsForge dashboard → Authentication, or `PUT /api/auth/smtp-config` /
  `PUT /api/auth/config` with the admin `ACCESS_API_KEY` as Bearer.

## UI features

- **Wide dashboard**: diagnose area (2/3) + sticky history rail (1/3); stacks below 1024px.
- **History rail**: search (root cause/namespace), click a row → full diagnosis loads in the main card.
- **Three themes** (header toggle, persisted in localStorage): Light ☀ / Dark 🌙 / Eye care 👁
  (dark + warm sepia filter — night-shift style).
- **Diagnosis card**: numbered root-cause chips, fix steps with copyable command blocks,
  collapsed Explanation/Prevention, color-coded confidence.
- **Profile**: name + optional avatar (upload/remove), header link.
- Monochrome stroke-SVG icons only (no colored emojis).

## Investigating & testing kub pods

### From the UI
Sign in → pick cluster in dropdown → **Investigate Cluster** → watch 7-step realtime progress →
diagnosis card. History saves automatically (with evidence).

### Via API (curl)
```bash
TOKEN=$(curl -s -X POST 'http://localhost:7130/api/auth/sessions?client_type=mobile' \
  -H 'Content-Type: application/json' \
  -d '{"email":"smoke-test@example.com","password":"<your-test-password>"}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['accessToken'])")

curl -s -X POST http://localhost:8000/investigate \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"context":"kind-kubs-troubleshoot-cluster"}' | python3 -m json.tool
```
(`context` optional — kubeconfig context name; omitted = current context.)

### Creating failure scenarios (test pods)

**1. CrashLoopBackOff / failed command (restart Never)** — note: `sh` rejects `exit -1`; use `exit 1`:
```yaml
# nginx-exit.yaml
apiVersion: v1
kind: Pod
metadata:
  name: nginx-crash-test
  namespace: default
spec:
  restartPolicy: Never
  containers:
  - name: nginx
    image: nginx:latest
    command: ["sh", "-c", "exit 1"]
```
```bash
kubectl apply -f nginx-exit.yaml
```

**2. Missing env var (CrashLoopBackOff with clear log line):**
```yaml
apiVersion: apps/v1
kind: Deployment
metadata: { name: payment-service, namespace: default }
spec:
  replicas: 1
  selector: { matchLabels: { app: payment-service } }
  template:
    metadata: { labels: { app: payment-service } }
    spec:
      containers:
      - name: app
        image: busybox:1.36
        command: ["sh", "-c", "if [ -z \"$DATABASE_URL\" ]; then echo 'FATAL: DATABASE_URL missing'; exit 1; fi; sleep 3600"]
```

**3. ImagePullBackOff (bad tag):**
```yaml
apiVersion: apps/v1
kind: Deployment
metadata: { name: web-frontend, namespace: default }
spec:
  replicas: 1
  selector: { matchLabels: { app: web-frontend } }
  template:
    metadata: { labels: { app: web-frontend } }
    spec:
      containers:
      - name: web
        image: nginx:this-tag-does-not-exist-v99
```

**4. OOMKilled (tiny memory limit):**
```yaml
apiVersion: apps/v1
kind: Deployment
metadata: { name: memory-hog, namespace: default }
spec:
  replicas: 1
  selector: { matchLabels: { app: memory-hog } }
  template:
    metadata: { labels: { app: memory-hog } }
    spec:
      containers:
      - name: hog
        image: busybox:1.36
        command: ["sh", "-c", "while true; do x=$(head -c 50m /dev/zero | tr '\\0' 'a'); sleep 1; done"]
        resources:
          limits: { memory: 32Mi }
          requests: { memory: 32Mi }
```

**5. Service selector mismatch (no endpoints):**
```yaml
apiVersion: v1
kind: Service
metadata: { name: api-service, namespace: default }
spec:
  selector: { app: totally-wrong-label }
  ports: [{ port: 80, targetPort: 80 }]
---
apiVersion: apps/v1
kind: Deployment
metadata: { name: api-backend, namespace: default }
spec:
  replicas: 1
  selector: { matchLabels: { app: api-backend } }
  template:
    metadata: { labels: { app: api-backend } }
    spec:
      containers:
      - name: api
        image: nginx:alpine
```

Apply all / clean up:
```bash
kubectl apply -f <file.yaml>
kubectl get pods -A                    # watch failure states (Error/ImagePullBackOff/OOMKilled)
# …run investigation, grade the diagnosis…
kubectl delete deploy payment-service web-frontend memory-hog api-backend
kubectl delete svc api-service
kubectl delete pod nginx-crash-test
```

**What the agent detects** (evidence-driven): pod status labels (CrashLoopBackOff incl. restartCount≥3
rule, ImagePullBackOff, OOMKilled, Pending, Error + **exit_code**), log keyword filtering (30 lines max),
event reasons filtered to a **60-minute freshness window** (stale ghost events excluded), deployment
replica/condition health, service selector/endpoint/DNS checks.

## Key design decisions (why it works this way)

- **One LLM call** per investigation, ≤120s hard budget (worker-thread wall-clock stop; httpx timeouts
  are per-operation and can't bound slow-drip responses), ≤1 retry on 429/5xx/timeout, one
  JSON-repair round with **original context** re-sent.
- **All-error evidence → 502** ("Unable to connect to Kubernetes cluster…") with **no LLM call** —
  never pay to hallucinate over an error payload. All-healthy → LLM still runs ("No issues detected").
- **Progress/history writes never break a run** (`_safe_patch` swallows failures).
- **Auth required** on `/investigate` and `/clusters` (InsForge bearer, fail closed).
- **Evidence archived** with every diagnosis (`evidence` jsonb: pods/logs/events/deployments/network).
- **Multi-cluster kubeconfig**: `kind-*` → `<name>-control-plane:6443`; other `127.0.0.1` servers →
  `host.docker.internal:<port>` + `tls-server-name: localhost` (entrypoint rewrite).
- **InsForge is self-hosted only** — never run cloud/platform CLI commands (cloud sign-ins are dead).
