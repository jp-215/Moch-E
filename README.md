# Moch-E

A project-management platform-as-a-service that does the job of a project manager: it
**ingests** sources of truth (GitHub events, meeting notes, emails, verbal validations),
**discovers** delays, risks, and governance gaps, and **aggregates** everything into
role-based views and status reports for the development team and the business.

Source of truth for requirements: [`Moch-E Build Prompt.md`](./Moch-E%20Build%20Prompt.md).
Architecture diagram: `Moch-E AWS Architecture.drawio`.

## Repository layout

```
/web                  React + TypeScript SPA (Vite) — placeholder until Phase 1
/packages/sdk         generated TypeScript SDK — placeholder until Phase 1
/openapi/moch-e.yaml  OpenAPI 3.1 API contract (source of truth for the API)
/services
  /common             shared Pydantic models, constants, rules
  /pm_api             pm-api Lambda
  /dev_api            dev-api Lambda
  /event_processor    event-processor Lambda
/infra                AWS CDK v2 app (Python)
/scripts              seed data and local helpers
/docs/adr             architecture decision records
```

## Toolchain

- **Python 3.12** managed with [uv](https://docs.astral.sh/uv/) (one workspace: `services/*` + `infra`)
- **TypeScript** with pnpm workspaces (`web`, `packages/*`)
- **AWS CDK v2** (Python) — stacks per environment: `identity`, `data`, `api`, `edge`, `observability`
- Region `us-east-1`; every resource tagged `project=moch-e`, `env=<env>`

## Getting started

```bash
uv sync                               # Python deps for services + infra
uv run ruff check . && uv run mypy    # lint + typecheck
uv run pytest                         # unit tests (incl. CDK assertions)

cd infra
uv run cdk synth -c env=dev           # synthesize
uv run cdk deploy -c env=dev --all    # deploy to dev
```

Seed the dev Cognito users (after the identity stack is deployed):

```bash
uv run python scripts/seed_users.py --env dev
```

## Environments

`dev`, `staging`, `prod` — separate CDK stack sets in one account (see ADR-0002).
DynamoDB tables keep `RemovalPolicy.RETAIN` everywhere; deletion protection is on in
staging and prod. MFA (TOTP) is optional in dev and required in prod.

## Build phases

Phases 0–7 are defined in §14 of the build brief. Each phase ends deployed to `dev`
with tests passing and a written summary (see `docs/phase-*-summary.md`).
Current status: **Phases 0–7 built** — governance core, development tracking,
GitHub ingestion, business visibility & reports, chat shell, and edge/hardening.
Open items: custom domain (ADR-0004), Railway hosting token, staging/prod release
pipeline on version tags. Operations: `docs/runbook.md`.
