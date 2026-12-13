# Phase 1 — identity and access: summary (2026-12-13)

## What was built

- **Permission module** (`services/common/permissions.py`): the full §4 matrix as
  pure code — `Action` enum, `PermissionContext` for ownership/lifecycle
  conditions, `is_allowed`, multi-group `any_role_allowed`, `audit_scope`, and
  `REASON_REQUIRED`. Every matrix row has allowed + refused tests (30 rows/variants).
- **Auth module**: `AuthContext` parsed from the API Gateway Cognito authorizer
  claims (`sub`, `email`, `cognito:groups` in all 3 shapes), `require_group` → 403
  problem+json.
- **pm-api** (real routes): `GET /me` (profile, groups, projects via Projects GSI1),
  `GET /projects`, `GET /pm/portfolio` (PM-gated), **invite flow**
  `POST /pm/projects/{id}/members` (creates the Cognito user if needed, adds to the
  role group, writes the membership **and the `member.invited` activity in one
  `TransactWriteItems`**), `DELETE .../members/{userId}` (same, `member.removed`),
  `GET /business/.../requirements` skeleton (BUSINESS-gated). RFC 7807 errors.
- **dev-api**: `GET /dev/tasks` skeleton gated to DEVELOPER/PM.
- **API stack deployed**: REST API with Cognito authorizer on every method (CORS
  preflight excepted), arm64 container-image Lambdas (Powertools, X-Ray active),
  access logs, INFO logging, throttling (50 rps / 100 burst). pm-api's role carries
  the **Activities append-only managed policy** (explicit Deny update/delete) plus
  scoped `cognito-idp:Admin*` on the pool only.
- **SDK**: `@moch-e/sdk` generated from `openapi/moch-e.yaml`
  (openapi-typescript + openapi-fetch); `createMochEClient({baseUrl, getIdToken})`
  attaches the raw ID token and throws typed `MochEApiError` on problem+json.
- **Frontend** (`/web`, Vite + React + TS strict + Tailwind v4): Amplify Auth
  sign-in with new-password, TOTP and forgot-password flows; role landing pages
  (PM → Portfolio, DEVELOPER → My tasks, BUSINESS → Epic status); role switcher for
  multi-group users; runtime `/config.js`; nginx Dockerfile with SPA fallback,
  gzip, security headers + CSP.
- **CI**: SDK-matches-spec check and web build added to the TypeScript job.

## Verified (live against dev)

- No token → 401. `pm@` → `GET /me` 200 with claims; `GET /pm/portfolio` 200.
- `dev@` on `/pm/portfolio` → **403** problem+json ("requires one of the roles: PM").
- `biz@` on `/dev/tasks` → **403**; `dev@` → 200.
- Browser smoke test: all three seed users signed in through the real UI and landed
  on their role's page (screenshots taken during the run).
- **Auth header format confirmed (§9.1): the REST authorizer accepts the raw ID
  token without a Bearer prefix** — SDK matches.
- 84 Python tests green (matrix, auth, repositories with moto, handlers, CDK
  assertions); mypy strict, ruff, TS typecheck, `cdk synth` all clean.

API: `https://juf43d89rj.execute-api.us-east-1.amazonaws.com/dev/`

## How to demo

```bash
pnpm --filter @moch-e/web dev     # http://localhost:5173
# sign in as pm@/dev@/biz@example.com (dev passwords were set out-of-band;
# reset any time: aws cognito-idp admin-set-user-password --user-pool-id us-east-1_KG3R2uCl7 ...)
```

## What is left / notes

- Still on **root credentials** — create an IAM admin + the GitHub OIDC deploy role.
- CI deploy job (ECR push, cdk deploy, Railway, Playwright smoke) still disabled;
  Railway project/token not yet provided.
- Invite flow returns 404 until a project exists — project creation is Phase 2.
- Next: **Phase 2 — governance core** (projects/members/epics CRUD, the full
  requirement lifecycle with verbal validation, versions, change requests, source
  capture, optimistic locking, audit log view).
