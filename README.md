# Moch-E

A project-management platform-as-a-service that does the job of a project
manager: it **ingests** sources of truth (GitHub events, meeting notes,
emails, verbal validations), **discovers** delays, risks, and governance
gaps, and **aggregates** everything into role-based views and status reports
for the development team and the business.

Product requirements: [`docs/Moch-E Build Prompt.md`](docs/Moch-E%20Build%20Prompt.md)
(the source of truth). Architecture diagram: `docs/Moch-E AWS Architecture.drawio`.

## Repository map

| Directory | What lives there | Its own guide |
|---|---|---|
| [`frontend/`](frontend/) | React SPA (`web/`), generated TypeScript SDK (`sdk/`), Amplify Hosting build spec | [`frontend/README.md`](frontend/README.md) |
| [`backend/`](backend/) | The three Lambdas (`lambdas/`), the shared rules/domain library (`common/`), the OpenAPI contract (`openapi/`) | [`backend/README.md`](backend/README.md) |
| [`cloud/`](cloud/) | AWS CDK v2 app — every AWS resource as code | [`cloud/README.md`](cloud/README.md) |
| [`docs/`](docs/) | Product brief, ADRs, runbook, phase summaries | `docs/runbook.md`, `docs/adr/` |
| [`scripts/`](scripts/) | Dev-only seeds and helpers (`seed_users.py`, `seed.py`, `get_token.py`) | header comments |

Cross-cutting roots: `pnpm-workspace.yaml` + `package.json` (TypeScript
workspaces), `pyproject.toml` + `uv.lock` (Python workspace),
`.github/workflows/ci.yml` (CI/CD), `CLAUDE.md` (AI-assistant onboarding).

## Quick start

```bash
# Python (backend + cloud)
uv sync --all-packages && source .venv/bin/activate
ruff check . && mypy && pytest            # 115 tests

# TypeScript (frontend)
pnpm install && pnpm typecheck
pnpm --filter @moch-e/web dev             # http://localhost:5173

# AWS (cloud)
cd cloud && cdk synth -c env=dev --quiet
```

Dev sign-ins and environment URLs: see `docs/runbook.md`.

## How the pieces talk

```
Browser → frontend/web (Amplify Hosting / Railway)
   │  Amplify Auth ──► Cognito (cloud: identity stack)
   │  frontend/sdk ──► API Gateway (cloud: api stack, WAF rate-limited)
   │                      ├── backend/lambdas/pm_api      /me /projects /pm /business
   │                      └── backend/lambdas/dev_api     /dev
GitHub webhooks ──► /ingest/github → SQS → backend/lambdas/event_processor
EventBridge (daily) ─────────────────► SQS ┘
All Lambdas ──► DynamoDB (cloud: data stack) — rules in backend/common
```

## Build phases

Phases 0–7 of the brief are complete and deployed to `dev`
(`docs/phase-*-summary.md`). Open items are tracked in `CLAUDE.md`.
