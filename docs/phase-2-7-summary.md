# Phases 2–7 — summary (2026-12-13)

All six remaining phases were built, tested, deployed to `dev`, and verified
live (API smoke + browser walkthrough). 115 Python tests green; mypy strict,
ruff, TS strict, and `cdk synth` for dev/staging/prod all clean.

## Phase 2 — governance core

- Projects/members/epics CRUD with ULID ids, the `PROJECTKEY#` uniqueness
  lock, atomic req/task counters, and per-project health thresholds.
- **Requirement lifecycle (§5.2) as a pure state machine**
  (`rules_requirements.py`) with every transition and guard unit-tested:
  submit needs title+description+≥1 source; send_for_validation needs AC +
  priority + epic (+ reason when the PM changes the business's proposed
  priority); approve = business in-app or PM-recorded **verbal validation**
  (who/when/where/note, confirm-in-app flow, 3-business-day governance
  surfacing); reject/withdraw/request-changes rules; immutable **version
  snapshots** (`REQ#k#V#0001`) on approval; **change requests** reopen review
  with `changePending`, approval mints v(n+1) and restores the baseline status.
- Source capture (§5.5): six types, 50 KB cap, immutable, supersedes chain.
- **Every write carries its Activity in one `TransactWriteItems`**; optimistic
  locking everywhere (`expectedVersion` → 409 with allowed transitions).
- Role-scoped audit log (§4 row 25): PM everything, developers their tasks,
  business their requirements.

## Phase 3 — development tracking & visibility

- Task state machine (§5.3) with the approved-scope trace rule (bugs/chores
  exempt), PR-merge gate on DONE, PM overrides (reason → `override.applied`),
  cancel/reopen, blocker raise/resolve with previous-status restore, due-date
  changes (reason + `dueDateHistory` + slippage).
- Health flags (§6.1) + epic RAG as pure code over snapshots; board, my
  tasks, task detail with approved-requirement AC + scope-change flag,
  person drill-down, portfolio RAG.

## Phase 4 — GitHub

- `/ingest/github` (no auth) → mapping template → KMS-encrypted SQS (+DLQ,
  maxReceiveCount 5) → event-processor Lambda. **HMAC verified first**;
  invalid signatures dropped + `InvalidWebhookSignature` metric/alarm.
- push/pull_request/pull_request_review handled; task keys parsed from
  branches/titles/messages via the `PROJECTKEY#` lookup; PR links maintained;
  auto IN_PROGRESS→IN_REVIEW on PR open and IN_REVIEW→DONE when every linked
  PR is merged (actor `GITHUB`); `lastActivityAt` touched.
- **Verified live** with signed payloads: open→IN_REVIEW, merge→DONE, bad
  signature dropped.

## Phase 5 — business visibility & reports

- §6.2 epic status view (shipped/in-progress with target+health+blockers/yet
  to ship + 14-day deadline changes), requirement tracker with "waiting on",
  pending actions, governance queue (7 sections), traceability
  (requirement→versions→tasks→PRs).
- StatusReports: deterministic template (§5.4) → PM edits → publish →
  business acknowledges; corrections via `supersedes`. **Daily digest** via
  EventBridge Scheduler (08:30 America/Los_Angeles) → SQS → drafts a DAILY
  report per project (verified live through the real queue).

## Phase 6 — chat shell

- Chat drawer on every page; `MeshClient`/`MeshEvent` interface exactly per
  §11; `StubMeshClient` streams the placeholder reply; `meshEnabled`/`meshUrl`
  runtime config switches later. ADR-0003 holds the access plan.

## Phase 7 — edge & hardening

- **CloudFront + WAF** (core rules, known bad inputs, IP reputation, rate
  limit) in front of API Gateway: `dxuh1woz208um.cloudfront.net` (no custom
  domain yet — ADR-0004). Verified live incl. Authorization forwarding.
- **Observability**: 10 alarms (api 5xx, p95, per-fn errors/throttles, DLQ
  depth, invalid signatures) — `moche-dev-api-5xx` test-fired successfully;
  `moche-dev` dashboard; CloudTrail management events → encrypted bucket.
- **CI/CD**: GitHub OIDC provider + `moche-github-deploy` role (trusts only
  `jp-215/Moch-E@main`, may assume the CDK bootstrap roles); merge-to-main
  deploy job enabled in ci.yml. `docs/runbook.md` written.

## Frontend (web/)

All §10 views for the three roles (16 project pages + portfolio/my-tasks
landings), project switcher, role switcher, typed SDK calls with problem+json
surfacing and expectedVersion on writes. Verified in the browser with seeded
data: business epic-status/tracker/pending-actions (approved CP2-R4 live
through the UI), PM portfolio→overview→inbox, chat drawer stub.

## Seed & demo

`scripts/seed.py` (one-shot, dev-only) creates CP2 per §15: R1/R2 SHIPPED
with DONE features, R4 PENDING_VALIDATION, R5 SUBMITTED, three sources; the
live demo mints CP2-R3. The §15 flow is also encoded as an automated
handler-level test (`services/pm_api/tests/test_scenario.py`).

## Left open (knowingly)

- Custom domain + ACM (ADR-0004) — needs a registered domain.
- Railway hosting — needs the owner's Railway login/token; the container
  (Dockerfile/nginx/entrypoint) is ready. Local: `pnpm --filter @moch-e/web dev`.
- Playwright smoke tests in CI; staging/prod release pipeline on version tags.
- Root AWS credentials still in use locally — switch to an IAM identity.
