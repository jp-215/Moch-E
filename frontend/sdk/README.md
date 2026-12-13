# @moch-e/sdk

Typed API client **generated** from `backend/openapi/moch-e.yaml`:
`src/schema.d.ts` comes from `pnpm --filter @moch-e/sdk generate` (never edit
it by hand); `src/index.ts` wraps it with `createMochEClient({ baseUrl,
getIdToken })`, raw-token auth, and typed problem+json errors. CI fails if
the generated schema drifts from the contract. Framework-agnostic so the
agentic mesh can reuse it later.
