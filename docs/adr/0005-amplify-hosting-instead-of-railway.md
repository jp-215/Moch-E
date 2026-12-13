# ADR-0005: Frontend hosted on AWS Amplify Hosting instead of Railway

- **Status:** Accepted
- **Date:** 2026-12-13
- **Deciders:** product owner

## Context

The brief (§3, §10) planned the SPA on Railway, outside AWS. The product
owner decided to host on AWS Amplify Hosting instead and created the app in
the console (app id `d1s8mwrg6xwasw`, name "Moch-E"), connected to the
GitHub repository's `main` branch. No custom domain will be used (ADR-0004
confirmation): the frontend lives at the default
`https://main.d1s8mwrg6xwasw.amplifyapp.com`.

## Decision

- Keep the owner-created, repo-connected Amplify app as the deployment
  mechanism: every push to `main` builds `web/` via the root `amplify.yml`
  (pnpm workspace build, artifacts from `web/dist`) — this replaces the
  Railway step in §13's pipeline.
- The SPA rewrite rule (all non-asset paths → `/index.html` 200) is set on
  the app so client-side routing works.
- Runtime config: `web/public/config.js` is committed with the dev
  environment's public values (API URL, Cognito ids — not secrets), so the
  static build is self-contained. Per-env Amplify branches/apps can override
  it later by generating `config.js` in the build phase.
- The API's CORS (API Gateway preflight + Lambda `CORS_EXTRA_ORIGINS`) allows
  the Amplify origin via `EnvConfig.web_origin`.
- The app itself stays console-managed (not CDK): importing the owner's app
  into IaC would risk replacing it; the origin is pinned in config instead.

## Consequences

The frontend now lives inside AWS, so "the browser reaches AWS only through
Amplify Auth and the SDK" still holds for data; the Docker/nginx/Railway
packaging in `web/Dockerfile` remains usable but is no longer the deploy
path. The §5.6 CSP now relies on Amplify custom headers if needed (not set
in v1).
