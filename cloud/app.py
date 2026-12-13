"""Moch-E CDK app.

Synthesize/deploy one environment at a time:
    uv run cdk synth  -c env=dev
    uv run cdk deploy -c env=dev --all

Stacks per §7 of the brief: identity, data, api, edge, observability.
api/edge/observability are shells in Phase 0 and are filled in later phases.
"""

import aws_cdk as cdk

from stacks.api_stack import ApiStack
from stacks.cicd_stack import CicdStack
from stacks.config import get_env_config
from stacks.data_stack import DataStack
from stacks.edge_stack import EdgeStack
from stacks.identity_stack import IdentityStack
from stacks.observability_stack import ObservabilityStack

app = cdk.App()

env_name = str(app.node.try_get_context("env") or "dev")
cfg = get_env_config(env_name)
aws_env = cdk.Environment(region=cfg.region)

data = DataStack(app, f"moche-{cfg.name}-data", cfg=cfg, env=aws_env)
identity = IdentityStack(app, f"moche-{cfg.name}-identity", cfg=cfg, env=aws_env)
api = ApiStack(
    app,
    f"moche-{cfg.name}-api",
    cfg=cfg,
    user_pool=identity.user_pool,
    tables=dict(data.tables),
    data_key=data.kms_key,
    activities_append_only_policy=data.activities_append_only_policy,
    env=aws_env,
)
edge = EdgeStack(app, f"moche-{cfg.name}-edge", cfg=cfg, api=api.api, env=aws_env)
observability = ObservabilityStack(
    app,
    f"moche-{cfg.name}-observability",
    cfg=cfg,
    api=api.api,
    functions=[api.pm_fn, api.dev_fn, api.event_fn],
    dlq=api.dlq,
    env=aws_env,
)

# Account-level singletons (OIDC provider + deploy role) ride the dev context.
if cfg.name == "dev":
    CicdStack(app, "moche-cicd", env=aws_env)

cdk.Tags.of(app).add("project", "moch-e")
cdk.Tags.of(app).add("env", cfg.name)

app.synth()
