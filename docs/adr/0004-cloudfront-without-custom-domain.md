# ADR-0004: CloudFront + WAF without a custom domain for now

- **Status:** Accepted — confirmed by the product owner on 2026-12-13:
  no custom domain will be used; the default AWS domains are final
  (CloudFront for the API edge, amplifyapp.com for the frontend).
- **Date:** 2026-12-13
- **Deciders:** product owner, lead engineer

## Context

§7 calls for Route 53 + ACM with `api.<domain>` in front of CloudFront + WAF.
No domain has been registered or provided yet.

## Decision

Deploy CloudFront (caching disabled, Authorization forwarded via the
AllViewerExceptHostHeader policy) with AWS WAF (core rule set, known bad
inputs, IP reputation, 2000 req/5min rate limit) in front of API Gateway now,
reachable at the distribution's `*.cloudfront.net` domain. The SPA keeps
calling the execute-api URL until the frontend config is switched. When a
domain exists: add an ACM cert (us-east-1), alias `api.<domain>` to the
distribution, and flip `apiBaseUrl`.

A second decision rides along: the integration layer (SQS queues, the GitHub
secret) uses its own CMK (`moche-<env>-integration`) instead of the data
stack's key — Secrets Manager grants write via-service statements into the
key policy, which would otherwise create a cross-stack dependency cycle.

## Consequences

The full §15 demo runs through CloudFront already; only the vanity hostname
is missing. Phase 7's "demo through api.<domain>" is deferred until a domain
arrives.
