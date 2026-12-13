# frontend/

Everything the browser runs: the React SPA, the typed API client, and the
Amplify Hosting build configuration.

```
frontend/
├── web/           the Vite + React 18 + TypeScript (strict) + Tailwind v4 SPA
│   ├── src/       application code — see web/src/README.md for the internal map
│   ├── public/config.js   runtime config (API URL, Cognito ids — public values)
│   ├── Dockerfile + nginx.conf + docker-entrypoint.sh   container packaging
│   └── dist/      build output (generated)
├── sdk/           @moch-e/sdk — typed client GENERATED from backend/openapi/moch-e.yaml
│   └── src/index.ts (hand-written wrapper) + src/schema.d.ts (generated)
└── amplify.yml    AWS Amplify Hosting build spec (also stored on the Amplify app)
```

## Build

```bash
pnpm install                              # from the repo root (workspace)
pnpm --filter @moch-e/sdk generate        # regenerate after any openapi change
pnpm --filter @moch-e/web typecheck
pnpm --filter @moch-e/web build           # outputs frontend/web/dist
```

## Run locally

```bash
pnpm --filter @moch-e/web dev             # http://localhost:5173
```

`web/public/config.js` carries the dev environment's public values, so local
dev talks to the real dev API. Sign-ins: see `docs/runbook.md`.

## Test

`pnpm typecheck` (strict TS) is the current gate; Playwright smoke tests are
an open item. The API behavior itself is covered by the backend test suite.

## Deploy

**Primary — AWS Amplify Hosting (ADR-0005):** app `d1s8mwrg6xwasw`, URL
https://main.d1s8mwrg6xwasw.amplifyapp.com. Every push to `main` builds using
`amplify.yml` (artifacts from `frontend/web/dist`; SPA rewrite rule set on
the app). Re-run a build:

```bash
aws amplify start-job --app-id d1s8mwrg6xwasw --branch-name main --job-type RELEASE
```

**Secondary — Railway (container):** `web/Dockerfile` is a multi-stage
Node-build → nginx image whose entrypoint writes `/config.js` from env vars
(`API_BASE_URL`, `COGNITO_USER_POOL_ID`, `COGNITO_CLIENT_ID`, `MESH_ENABLED`,
`MESH_URL`). Deploy with `railway up` from the repo root (set
`RAILWAY_DOCKERFILE_PATH=frontend/web/Dockerfile`).

Any new hosting origin must be added to the API's CORS allow-list:
`cloud/stacks/config.py` → `EnvConfig.web_origin(s)`, then redeploy the api
stack.

## Conventions

- Data fetching: TanStack Query; every write sends `expectedVersion` and
  surfaces problem+json errors (409s include the allowed transitions).
- All API calls go through `@moch-e/sdk` — no hand-rolled fetches.
- Auth: Amplify Auth (Cognito SRP). The ID token goes in `Authorization`
  as the raw token, no `Bearer` prefix.
