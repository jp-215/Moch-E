# backend/

The API: three container-image Lambdas plus the shared domain library they
all import. **Business rules never live in a Lambda** — Lambdas orchestrate;
rules and data access live in `common/`.

```
backend/
├── lambdas/                     ← the deployable units (one Docker image each)
│   ├── pm_api/                  /me, /projects/*, /pm/*, /business/*
│   │   └── src/moche_pm_api/    handler.py + shared_routes / pm_routes / business_routes + deps.py
│   ├── dev_api/                 /dev/* (board, tasks, updates, blockers, links)
│   │   └── src/moche_dev_api/handler.py
│   └── event_processor/         SQS consumer: GitHub webhooks (HMAC first), daily digest
│       └── src/moche_event_processor/handler.py
├── common/                      ← shared library (pip package moche-common)
│   └── src/moche_common/
│       ├── rules_requirements.py / rules_tasks.py / rules_health.py   state machines & flags (§5, §6)
│       ├── permissions.py       the §4 role/action matrix
│       ├── insights.py          read-side views: rollups, RAG, status view, governance queue,
│       │                        traceability, pending actions, report template
│       ├── repositories.py + repo_requirements / repo_tasks / repo_sources / repo_reports / repo_activities
│       ├── txn.py               TransactWriteItems helpers (activity + optimistic locking)
│       ├── auth.py / problems.py / activities.py / constants.py / models.py
│       └── …
└── openapi/moch-e.yaml          the API contract (source of truth; frontend/sdk is generated from it)
```

Each Lambda package: `pyproject.toml` (deps), `src/<package>/` (code),
`tests/` (pytest + moto), `Dockerfile` (built from the **repo root** so it
can copy `backend/common`).

## Invariants (§5 of the brief — never relax)

- Every state change writes its Activity **in the same DynamoDB
  transaction** (`txn.run`); the Activities table is append-only (IAM Deny
  on update/delete).
- Optimistic locking on every mutable item: writes take `expectedVersion`,
  a mismatch returns 409 problem+json with `allowedTransitions`.
- Permissions are enforced here (group + project membership + action rule),
  not in the UI.

## Test

```bash
uv sync --all-packages && source .venv/bin/activate    # from repo root
pytest backend -q            # unit + handler tests (moto-backed, no AWS)
pytest backend/lambdas/pm_api/tests/test_scenario.py   # the full §15 demo flow
mypy && ruff check .
```

## Build & deploy

Lambdas ship as arm64 container images, built and deployed by the CDK app:

```bash
docker build -f backend/lambdas/pm_api/Dockerfile .    # local image check
cd cloud && cdk deploy -c env=dev moche-dev-api        # build + push + deploy all three
```

API shape changes: edit `openapi/moch-e.yaml`, implement the route, then
`pnpm --filter @moch-e/sdk generate` (CI fails if the SDK drifts from the
contract).
