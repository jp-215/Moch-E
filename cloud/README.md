# cloud/

Every AWS resource, as code: an AWS CDK v2 app (Python). One stack set per
environment (`dev`, `staging`, `prod`), selected with `-c env=<name>`.

```
cloud/
├── app.py                 stack wiring + global tags (project=moch-e, env=<env>)
├── cdk.json               CDK entry point (uv-run)
├── stacks/
│   ├── config.py          per-env settings (MFA, retention, deletion protection, web origin)
│   ├── data_stack.py      KMS CMK + the 6 DynamoDB tables (§8 GSIs) + the
│   │                      Activities append-only IAM policy
│   ├── identity_stack.py  Cognito user pool (invite-only, TOTP), PM/DEVELOPER/BUSINESS
│   │                      groups, SPA client
│   ├── api_stack.py       API Gateway (Cognito authorizer) + the three Lambda images,
│   │                      /ingest/github → SQS(+DLQ) → event-processor, EventBridge
│   │                      daily digest, GitHub secret, REGIONAL WAF rate limiter,
│   │                      CORS to the frontend origin
│   ├── edge_stack.py      CloudFront + WAF (managed rules + rate limit) in front of the API
│   ├── observability_stack.py  10 alarms, CloudWatch dashboard, CloudTrail
│   └── cicd_stack.py      GitHub OIDC provider + moche-github-deploy role (no keys)
└── tests/                 CDK assertion tests (pytest)
```

Resource naming: `moche-<env>-<thing>`. Stacks: `moche-<env>-{data,identity,api,edge,observability}` + account-level `moche-cicd`.

## Commands

```bash
uv sync --all-packages && source ../.venv/bin/activate   # from cloud/ (or activate at root)
cdk synth -c env=dev --quiet          # must stay clean for dev|staging|prod
pytest tests -q                       # CDK assertions
cdk deploy -c env=dev --all --require-approval never
cdk diff -c env=dev moche-dev-api     # review before deploying one stack
```

Docker must be running for deploys that rebuild Lambda images (assets build
from the **repo root** context).

## Guard rails

- DynamoDB: PITR on, `RemovalPolicy.RETAIN` everywhere, deletion protection
  in staging/prod. **Never change key schemas once data exists.**
- Secrets only in Secrets Manager (`moche-<env>-github`); never in code or
  frontend config.
- Changing `prod` requires explicit owner approval (brief §0).
- CI deploys via the OIDC role; no long-lived AWS keys anywhere.

Operational details (URLs, alarms, DLQ drain, webhook setup): `docs/runbook.md`.
