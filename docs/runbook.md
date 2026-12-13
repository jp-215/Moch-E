# Moch-E runbook

## Environments

| Env | Deploy | Notes |
|---|---|---|
| dev | `cd infra && uv run cdk deploy -c env=dev --all` (or merge to `main` → GitHub Actions OIDC) | MFA optional, deletion protection off |
| staging / prod | release on a version tag, gated by a GitHub Environment approval (§13) | MFA required, deletion protection on |

Stacks per env: `moche-<env>-{data,identity,api,edge,observability}` plus the
account-level `moche-cicd` (GitHub OIDC provider + `moche-github-deploy` role).

## URLs and ids (dev)

- API (direct): CloudFormation output `moche-dev-api.ApiUrl`
- API (edge, WAF): output `moche-dev-edge.EdgeDomain` (CloudFront)
- GitHub webhook receiver: output `moche-dev-api.IngestUrl`
- Cognito: pool `us-east-1_KG3R2uCl7`, SPA client `sjgu8eeuq0msv2odn9i7k6auq`
- Dashboard: CloudWatch → `moche-dev`

## GitHub webhook setup (Phase 4)

1. Read the webhook secret:
   `aws secretsmanager get-secret-value --secret-id moche-dev-github --query SecretString --output text`
   → the `webhookSecret` field.
2. In the test repository: Settings → Webhooks → Add webhook:
   - Payload URL: the `IngestUrl` output
   - Content type: `application/json`
   - Secret: the `webhookSecret` value
   - Events: pushes, pull requests, pull request reviews.
3. Branch names / PR titles / commit messages must mention task keys
   (for example `CP2-4`) to link activity.

Invalid signatures are dropped and counted — alarm
`moche-dev-invalid-webhook-signatures`.

## Alarms (all in CloudWatch, prefix `moche-<env>-`)

api-5xx, api-p95 (>3s for 15m), `<fn>`-errors, `<fn>`-throttles,
ingest-dlq-depth (>0), invalid-webhook-signatures. Test an alarm:
`aws cloudwatch set-alarm-state --alarm-name moche-dev-api-5xx --state-value ALARM --state-reason test`

## DLQ drain

Messages land in `moche-<env>-ingest-dlq` after 5 failed receives. Inspect:
`aws sqs receive-message --queue-url <dlq-url>`; redrive from the SQS console
(start DLQ redrive) once the processor bug is fixed.

## Seed / demo (dev only)

```bash
uv run python scripts/seed_users.py --env dev   # the three users
uv run python scripts/seed.py --env dev         # CP2 project, §15 data (one-shot)
uv run python scripts/get_token.py --email pm@example.com --password ...  # smoke tokens
```

## Frontend

Hosted on **AWS Amplify Hosting** (ADR-0005): app `d1s8mwrg6xwasw`,
URL https://main.d1s8mwrg6xwasw.amplifyapp.com. Every push to `main` builds
via the root `amplify.yml` (artifacts `web/dist`); re-run a build with
`aws amplify start-job --app-id d1s8mwrg6xwasw --branch-name main --job-type RELEASE`.
Local: `pnpm --filter @moch-e/web dev` → http://localhost:5173. Runtime
config is `web/public/config.js` (public dev values, committed). The
Docker/nginx packaging in `web/Dockerfile` remains for container hosting if
ever needed.

## Common incidents

- **409 on every write from the UI**: stale `expectedVersion` — reload the
  entity; the API returns the allowed transitions in the problem body.
- **Webhook events ignored**: check the signature alarm first, then that the
  task key appears in the branch/PR title, then the DLQ.
- **Daily digest missing**: EventBridge schedule `moche-<env>-daily-digest`
  → SQS → event-processor logs (`/moche/<env>/event-processor`).
