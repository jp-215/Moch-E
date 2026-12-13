# ADR-0003: Agentic mesh access plan (prepare, don't build)

- **Status:** Accepted (plan only — no mesh routes or clients built in v1)
- **Date:** 2026-12-12
- **Deciders:** product owner, lead engineer

## Context

The agentic mesh is built outside AWS; its internal design is still to come
(§11, §16). v1 ships only the chat UI shell with a `StubMeshClient`. We must
leave a clean connection point without building agent logic, prompts, or LLM
calls, and without weakening governance.

## Decision

When the mesh connects, it authenticates and acts as follows:

1. **Identity:** a dedicated Cognito app client on the existing `moche-<env>`
   user pool, using the **client-credentials grant** with custom scopes
   `moch-e/read` and `moch-e/propose` on a resource server. No user pool
   groups, no interactive login, no secret in frontend config.
2. **Access path:** the mesh calls the same public API (`api.<domain>`), never
   AWS data services directly. The product owner's direction is that an AI
   gateway fronts the mesh's tool calls, with the Moch-E API (and, through it,
   DynamoDB) exposed to agents as tools in an MCP-style contract — the mesh
   treats "query Moch-E data" as tooling, not as database access. The
   framework-agnostic TypeScript SDK (and a Python SDK generated from the same
   OpenAPI spec, when needed) is the client layer for those tools.
3. **Governance (§5.6):** everything the mesh writes carries actor type `MESH`
   and lands as a draft or proposal that a person with the right role approves.
   The mesh can never approve requirements, publish reports, or change due
   dates. The `moch-e/propose` scope maps to exactly those draft/proposal
   routes; `moch-e/read` to read routes.

## Consequences

Phase 1+ API code should keep the authorizer abstraction open to a second token
issuer path (user tokens vs. machine tokens with scopes). No mesh routes, no
resource server, and no app client are created until the mesh design arrives.
