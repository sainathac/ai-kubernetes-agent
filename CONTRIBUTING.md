# Contributing

Thanks for your interest in improving the AI Kubernetes Agent!

## Getting started

1. Fork and clone the repository
2. Follow the [Quickstart](README.md#quickstart) in the README (full details in [SPEC.md](SPEC.md))
3. Create a feature branch: `git checkout -b my-feature`

## Development

```bash
# Backend tests — must pass before any PR
cd backend && uv run pytest

# Frontend build — must pass before any PR
cd frontend && npm run build
```

## Guidelines

- **Never commit secrets** — `.env` files, API keys, and `.insforge/` are gitignored; keep it that way
- **Tests first** for backend behavior changes (the suite is the contract)
- **Don't break existing tests** — 47 should stay green
- Keep the code beginner-friendly and production-style: minimal, modular, no speculative abstractions
- Match the existing code style

## Reporting bugs

Open an issue with:
- What you expected vs. what happened
- Steps to reproduce (cluster state helps: `kubectl get pods -A`)
- Relevant backend logs (`docker logs <backend-container>`)
