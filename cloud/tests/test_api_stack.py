"""CDK assertions for the API stack (§7): authorizer on routes, arm64
container Lambdas with tracing, and the append-only policy on pm-api."""

import aws_cdk as cdk
from aws_cdk.assertions import Match, Template

from stacks.api_stack import ApiStack
from stacks.config import get_env_config
from stacks.data_stack import DataStack
from stacks.identity_stack import IdentityStack


def synth_api() -> Template:
    app = cdk.App()
    cfg = get_env_config("dev")
    data = DataStack(app, "data", cfg=cfg)
    identity = IdentityStack(app, "identity", cfg=cfg)
    api = ApiStack(
        app,
        "api",
        cfg=cfg,
        user_pool=identity.user_pool,
        tables=dict(data.tables),
        data_key=data.kms_key,
        activities_append_only_policy=data.activities_append_only_policy,
    )
    return Template.from_stack(api)


def test_lambdas_are_arm64_container_images_with_tracing() -> None:
    template = synth_api()
    functions = template.find_resources("AWS::Lambda::Function")
    assert len(functions) == 3
    for resource in functions.values():
        props = resource["Properties"]
        assert props["PackageType"] == "Image"
        assert props["Architectures"] == ["arm64"]
        assert props["TracingConfig"] == {"Mode": "Active"}


def test_methods_use_cognito_authorizer_except_preflight_and_ingest() -> None:
    template = synth_api()
    template.resource_count_is("AWS::ApiGateway::Authorizer", 1)
    methods = template.find_resources("AWS::ApiGateway::Method")
    unauthenticated = []
    for resource in methods.values():
        props = resource["Properties"]
        if props["HttpMethod"] == "OPTIONS":
            assert props["AuthorizationType"] == "NONE"
        elif props["AuthorizationType"] == "NONE":
            unauthenticated.append(props)
        else:
            assert props["AuthorizationType"] == "COGNITO_USER_POOLS"
    # Exactly one open route: POST /ingest/github straight to SQS (§7).
    assert len(unauthenticated) == 1
    assert unauthenticated[0]["HttpMethod"] == "POST"
    assert unauthenticated[0]["Integration"]["Type"] == "AWS"


def test_ingest_queue_dlq_and_scheduler() -> None:
    template = synth_api()
    template.resource_count_is("AWS::SQS::Queue", 2)
    queues = template.find_resources("AWS::SQS::Queue")
    ingest = next(
        r["Properties"]
        for r in queues.values()
        if r["Properties"]["QueueName"] == "moche-dev-ingest"
    )
    assert ingest["RedrivePolicy"]["maxReceiveCount"] == 5
    template.resource_count_is("AWS::Scheduler::Schedule", 1)
    template.has_resource_properties(
        "AWS::Scheduler::Schedule",
        {
            "ScheduleExpression": "cron(30 8 * * ? *)",
            "ScheduleExpressionTimezone": "America/Los_Angeles",
        },
    )
    template.resource_count_is("AWS::SecretsManager::Secret", 1)


def test_pm_fn_gets_append_only_policy_and_cognito_admin_actions() -> None:
    template = synth_api()
    roles = template.find_resources(
        "AWS::IAM::Role",
        {"Properties": {"ManagedPolicyArns": Match.any_value()}},
    )
    assert any(
        any(
            "ActivitiesAppendOnlyPolicy" in str(arn) for arn in r["Properties"]["ManagedPolicyArns"]
        )
        for r in roles.values()
    )
    template.has_resource_properties(
        "AWS::IAM::Policy",
        {
            "PolicyDocument": {
                "Statement": Match.array_with(
                    [
                        Match.object_like(
                            {
                                "Action": [
                                    "cognito-idp:AdminGetUser",
                                    "cognito-idp:AdminCreateUser",
                                    "cognito-idp:AdminAddUserToGroup",
                                ],
                                "Effect": "Allow",
                            }
                        )
                    ]
                )
            }
        },
    )


def test_stage_has_logging_tracing_and_throttling() -> None:
    template = synth_api()
    template.has_resource_properties(
        "AWS::ApiGateway::Stage",
        {
            "StageName": "dev",
            "TracingEnabled": True,
            "MethodSettings": Match.array_with(
                [
                    Match.object_like(
                        {
                            "LoggingLevel": "INFO",
                            "MetricsEnabled": True,
                            "ThrottlingRateLimit": 50,
                        }
                    )
                ]
            ),
        },
    )
