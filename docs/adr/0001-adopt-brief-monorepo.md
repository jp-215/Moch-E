# ADR-0001: Adopt the brief's monorepo; drop the Next.js + Bedrock scaffold

- **Status:** Accepted
- **Date:** 2026-12-12
- **Deciders:** product owner, lead engineer

## Context

The repository started as a Next.js 16 scaffold with an `@anthropic-ai/bedrock-sdk`
dependency. The build brief (source of truth) mandates a Vite + React SPA in `/web`
hosted on Railway, Python Lambda services, CDK infra — and explicitly forbids LLM
calls inside AWS (no Bedrock) in v1: the AI layer (agentic mesh) lives outside AWS.

## Decision

Replace the Next.js scaffold with the brief's §12 monorepo layout. Remove the
Bedrock dependency entirely. The product owner confirmed this on 2026-12-12.

## Consequences

Frontend work restarts from a Vite scaffold in Phase 1. No Bedrock usage anywhere
in the codebase; the mesh integrates later through its own placeholder contract
(ADR-0003).
