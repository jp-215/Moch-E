# CLAUDE.md — Moch-E

Moch-E is a project-management PaaS that mimics a project manager: it ingests
sources of truth (GitHub events, meeting notes, emails, verbal validations),
discovers delays/risks/governance gaps, and aggregates them into role-based
views and status reports. **`docs/Moch-E Build Prompt.md` is the source of truth**
for all product behavior (the .drawio diagram is secondary; its telemetry and
AdoptionMetrics boxes are out of scope). Visibility and governance outrank
everything else in trade-offs.

## Status

Phases 0–7 of §14 are built, tested, and deployed to `dev`. Summaries:
`docs/phase-0-summary.md`, `docs/phase-1-summary.md`, `docs/phase-2-7-summary.md`.
Operations: `docs/runbook.md`. Decisions: `docs/adr/`.

Open items: Playwright smoke in CI, staging/prod tag-release pipeline, local
AWS creds are still the root account (replace with IAM), CI deploy job's
OIDC handshake (fix pushed, last run unverified). No custom domain by owner
decision (ADR-0004). Frontend is on Amplify Hosting (ADR-0005):
https://main.d1s8mwrg6xwasw.amplifyapp.com — push to main auto-builds via
amplify.yml; the API rate limiter is a REGIONAL WAF on the dev stage.

## Layout

```
/frontend/web            React 18 + Vite + TS strict + Tailwind v4 SPA (all §10 views)
/frontend/sdk            typed client generated from backend/openapi/moch-e.yaml
/frontend/amplify.yml    Amplify Hosting build spec (also stored on the app)
/backend/openapi/moch-e.yaml  API contract — regenerate SDK after editing (CI enforces)
/backend/common          ALL business rules live here as pure code + repositories
/backend/lambdas/pm_api  /me /projects/* /pm/* /business/* (Powertools Routers)
/backend/lambdas/dev_api /dev/*
/backend/lambdas/event_processor  SQS consumer: GitHub webhooks (HMAC first), daily digest
/cloud                   CDK v2 Python; stacks: data, identity, api, edge, observability, cicd
/scripts                 seed_users.py, seed.py (§15 demo data, one-shot), get_token.py
```
Each area has its own README (frontend/, frontend/web/src/, backend/, cloud/).

## Commands

```bash
uv sync --all-packages && source .venv/bin/activate   # NOT plain `uv sync`
ruff check . && ruff format --check . && mypy && pytest   # 115 tests, keep green
pnpm install && pnpm typecheck && pnpm --filter @moch-e/web build
pnpm --filter @moch-e/sdk generate        # after any openapi change
cd cloud && cdk synth -c env=dev --quiet  # env ∈ dev|staging|prod
cd cloud && cdk deploy -c env=dev --all --require-approval never
pnpm --filter @moch-e/web dev             # app at http://localhost:5173
```

Dev sign-ins: pm@/dev@/biz@example.com — passwords in `.env.dev-credentials.json`
(local-only, gitignored, never committed). If the file is missing, reset a password:
`aws cognito-idp admin-set-user-password --user-pool-id us-east-1_KG3R2uCl7 --username pm@example.com --password '<new>' --permanent`
API tokens for curl: `python scripts/get_token.py --email ... --password ...`
(raw ID token in the Authorization header, **no Bearer prefix**).

## Dev environment (AWS account 190035265265, us-east-1)

- API: https://juf43d89rj.execute-api.us-east-1.amazonaws.com/dev/
- Edge (CloudFront+WAF): dxuh1woz208um.cloudfront.net
- Cognito pool us-east-1_KG3R2uCl7, SPA client sjgu8eeuq0msv2odn9i7k6auq
- Tables moche-dev-{projects,requirements,devtasks,activities,statusreports,sources}
- Seeded demo project CP2 = 01M9Q68WB6BWFRT76XT9W4ED6W (seed.py refuses to re-run)
- GitHub webhook secret: Secrets Manager `moche-dev-github`

## UI/UX direction (owner request, 2026-12-13 — not yet implemented)

The owner wants ONE simple UI/UX shared by all roles instead of many pages:
a single **bento-box dashboard** (card grid on one screen) that surfaces each
role's §10 content as tiles — e.g. portfolio/health RAG, requirements inbox,
board snapshot, pending actions, reports, epic status — with role/permissions
deciding which tiles render and what actions they expose. Keep the existing
typed SDK calls, guards, and per-role data scoping; collapse the navigation,
not the rules. The current multi-page views in `frontend/web/src/pages/` are
the building blocks to fold into tiles. Treat this as the next frontend task.

## Hard rules (from the brief — do not relax)

- Every state change writes its Activity **in the same TransactWriteItems**
  (`moche_common.txn`); Activities are append-only (IAM Deny on update/delete).
- Optimistic locking everywhere: writes take `expectedVersion`, mismatch → 409
  problem+json listing `allowedTransitions`.
- Business rules are pure code in `backend/common/.../rules_*.py` with every
  allowed AND refused case unit-tested; handlers only orchestrate.
- Permissions checked twice: API GW Cognito authorizer + per-action matrix
  (`permissions.py`, §4). UI hiding is convenience, never the boundary.
- The browser never touches AWS data services; no Bedrock/LLM calls inside AWS
  (mesh is an external placeholder — StubMeshClient + ADR-0003).
- Never change DynamoDB key schemas once data exists; never touch prod without
  asking; record judgment calls as ADRs in docs/adr/.

## Conventions & gotchas

- Python 3.12, uv workspace; mypy strict; ruff line length 100.
- DynamoDB: single-table-ish generic PK/SK + GSInPK/GSInSK per §8; repos pass
  **plain Python dicts** to `resource.meta.client.transact_write_items` (the
  resource client serializes — pre-serializing breaks it). Decimals leak into
  JSON as strings; coerce ints at the view layer when it matters.
- Requirement/task keys come from atomic counters on the project META item;
  create routes retry past taken keys (seeded CP2-R4/R5 are hardcoded).
- Tests live per-package with moto fixtures; the full §15 demo flow is
  `backend/lambdas/pm_api/tests/test_scenario.py` — extend it when flows change.
- Lambda images build from the **repo root** context (workspace dep on common);
  `.dockerignore` + asset excludes keep CDK hashes stable.
- Powertools Router: get request ids from `raw_event` (typed stubs lack
  `request_context`); routes may return `(body, status)` tuples.
- CI needs `uv sync --all-packages`; pnpm/action-setup must NOT pin a version
  (reads `packageManager` from package.json).
- Work on `main` was for the initial build only — future fixes/chores go on
  branches per the owner's instruction.
