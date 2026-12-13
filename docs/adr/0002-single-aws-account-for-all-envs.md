# ADR-0002: One AWS account for dev, staging and prod

- **Status:** Accepted
- **Date:** 2026-12-12
- **Deciders:** product owner, lead engineer

## Context

The brief (§7) recommends separate AWS accounts per environment but does not
require them. Only one account is available today.

## Decision

Run all three environments in a single account, region `us-east-1`, isolated by
env-prefixed stack and resource names (`moche-<env>-*`) and `env=<env>` tags.
Guardrails that compensate: deletion protection + `RemovalPolicy.RETAIN` on data
stores in staging/prod, least-privilege per-Lambda IAM roles scoped to
env-specific resource ARNs, and MFA required in staging/prod.

Staging mirrors prod's security posture (MFA required, deletion protection on)
even where the brief only specifies prod.

## Consequences

Simpler bootstrap and CI today; weaker blast-radius isolation than separate
accounts. Revisit before prod launch — migrating later means re-deploying stacks
into new accounts and migrating data, so the decision should be reviewed by the
end of Phase 7.
