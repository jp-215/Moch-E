# Phase 0 + data backbone — summary (2026-12-12)

## What was built

- **Monorepo** per §12, replacing the Next.js/Bedrock scaffold (ADR-0001): `/web` and
  `/packages/sdk` placeholders, `/openapi/moch-e.yaml` skeleton, `/services`
  (common + three Lambda stubs with Dockerfiles), `/infra` (CDK v2 Python),
  `/scripts`, `/docs/adr`. Python 3.12 via a uv workspace; pnpm workspace for TS.
- **`services/common`**: the full domain vocabulary from the brief (roles, actor
  types, requirement/task state enums, activity types, health flags, source types),
  base audited-item and problem+json models — with unit tests pinning them to the brief.
- **CDK stacks per env** (`-c env=dev|staging|prod`), all tagged `project=moch-e`,
  `env=<env>`:
  - `moche-<env>-data` (deployed): KMS CMK (rotating) + the 6 tables — projects,
    requirements, devtasks, activities, statusreports, sources — on-demand, PITR,
    CMK-encrypted, `RemovalPolicy.RETAIN`, deletion protection in staging/prod,
    GSIs exactly per §8 (1/2/3/2/1/1). Plus the **Activities append-only managed
    policy**: allow PutItem+reads, explicit Deny on UpdateItem/DeleteItem/BatchWriteItem.
  - `moche-<env>-identity` (deployed): Cognito pool `moche-dev`
    (`us-east-1_KG3R2uCl7`), invite-only, email sign-in, 12-char strong passwords,
    TOTP MFA optional in dev / required in staging+prod, groups PM/DEVELOPER/BUSINESS,
    SPA client (`sjgu8eeuq0msv2odn9i7k6auq`) with SRP+refresh, no secret,
    60-min access/id tokens, 30-day refresh.
  - `api`, `edge`, `observability`: shells (SSM placeholder each), filled in Phases 1–7.
- **CI** (`.github/workflows/ci.yml`): ruff + mypy(strict) + pytest, cdk synth for all
  three envs, pnpm lint/typecheck. Deploy job deferred to Phase 1 (OIDC, no keys).
- **Seeds**: `scripts/seed_users.py` created pm@/dev@/biz@example.com in their groups.
- **ADRs**: 0001 monorepo adoption, 0002 single AWS account for all envs,
  0003 agentic-mesh access plan (Cognito client-credentials + scopes; API-as-tooling
  via AI gateway / MCP-style contract; `MESH` actor governance).

## How to demo

```bash
uv sync --all-packages && source .venv/bin/activate
ruff check . && mypy && pytest                      # 20 tests green
cd infra && cdk synth -c env=dev --quiet            # synth clean (CLI >= 2.1149)
aws dynamodb list-tables                            # 6 moche-dev-* tables
aws cognito-idp list-users --user-pool-id us-east-1_KG3R2uCl7
```

Verified live: 6 tables with correct GSIs/PITR/KMS, 3 groups, 3 seed users in
FORCE_CHANGE_PASSWORD, pool invite-only with MFA OPTIONAL (dev).

## What is left / notes for review

- **Security note:** deploys ran with **root account credentials**
  (`arn:aws:iam::190035265265:root`). Create an IAM admin user/role (and later the
  CI OIDC role) and stop using root — recommended before Phase 1.
- CDK CLI was upgraded to 2.1150 (brew) to match aws-cdk-lib's schema.
- Next: **Phase 1 — identity and access**: invite flow, API Gateway + Cognito
  authorizer, pm-api/dev-api skeletons behind real routes, `GET /me`, the permission
  module with the full §4 matrix tests, SDK generation, frontend sign-in + role
  switcher, CI deploy via OIDC.
