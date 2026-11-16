# riwaq

Multi-tenant SaaS platform for Saudi businesses: POS, inventory, customers and loyalty,
e-invoicing, a no-code builder and an Arabic assistant. Every user-facing string is Arabic.

## Requirements
- Node 22+ (pnpm 9 is fetched automatically via `npx` if not installed)
- Python 3.12 via [uv](https://docs.astral.sh/uv/)
- Docker Desktop (Postgres 16, Redis 7, MinIO) — required for `dev` and the database tests

## Run locally
`make` is optional; every target also runs as `python scripts/tasks.py <task>`.

```bash
cp .env.example .env   # then fill in the values
make setup             # install JS and Python dependencies
make dev               # start everything with Docker Compose
```

Then open http://localhost:5173 (Vite dev) or http://localhost:8080 (Compose build).

## Checks
| task | what it runs |
|---|---|
| `make lint` | ruff, mypy (strict), eslint, tsc |
| `make test-api` | pytest |
| `make test-web` | vitest |
| `make audit` | Arabic audit, server-message audit, brand sweep, contrast, gitleaks |
| `make build` | production build of the web apps |
| `make test-all` | everything above in PRD order |

## Layout
`apps/` web clients · `services/api` FastAPI · `packages/` shared brand/ui/config schema ·
`templates/` business templates · `scripts/` audits and task runner · `infra/` Compose and Dockerfiles.
