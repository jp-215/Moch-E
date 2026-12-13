"""Data stack: KMS CMK, the six DynamoDB tables (§8), and the Activities
append-only IAM policy (§5.1).

Every table: single-table-style generic PK/SK strings, on-demand capacity,
PITR, CMK encryption, RemovalPolicy.RETAIN. Deletion protection follows the
environment (staging/prod only). GSIs use generic GSInPK/GSInSK attributes;
the repositories in services/common own the key formats.
"""

from dataclasses import dataclass, field

import aws_cdk as cdk
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_iam as iam
from aws_cdk import aws_kms as kms
from constructs import Construct

from stacks.config import EnvConfig


@dataclass(frozen=True)
class TableSpec:
    short_name: str
    gsi_count: int = 0
    # GSIs whose sort key is omitted (keys-only range not needed)
    gsi_without_sk: frozenset[int] = field(default_factory=frozenset)


# §8: Projects, Requirements, DevTasks, Activities, StatusReports, Sources
TABLE_SPECS: tuple[TableSpec, ...] = (
    TableSpec("projects", gsi_count=1),  # GSI1 USER#<userId> / PROJECT#<projectId>
    TableSpec("requirements", gsi_count=2),  # GSI1 status/updatedAt, GSI2 epic/reqKey
    TableSpec("devtasks", gsi_count=3),  # GSI1 assignee, GSI2 epic, GSI3 project-status
    TableSpec("activities", gsi_count=2),  # GSI1 entity/ts, GSI2 actor/ts
    TableSpec("statusreports", gsi_count=1),  # GSI1 status/periodStart
    TableSpec("sources", gsi_count=1),  # GSI1 type/occurredAt
)


class DataStack(cdk.Stack):
    def __init__(
        self, scope: Construct, construct_id: str, *, cfg: EnvConfig, **kwargs: object
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)  # type: ignore[arg-type]

        self.kms_key = kms.Key(
            self,
            "DataKey",
            alias=f"moche-{cfg.name}-data",
            description=f"Moch-E {cfg.name} CMK for DynamoDB, SQS, Secrets, CloudWatch Logs",
            enable_key_rotation=True,
            removal_policy=cdk.RemovalPolicy.RETAIN,
        )

        self.tables: dict[str, dynamodb.Table] = {}
        for spec in TABLE_SPECS:
            table = dynamodb.Table(
                self,
                f"{spec.short_name.capitalize()}Table",
                table_name=f"moche-{cfg.name}-{spec.short_name}",
                partition_key=dynamodb.Attribute(name="PK", type=dynamodb.AttributeType.STRING),
                sort_key=dynamodb.Attribute(name="SK", type=dynamodb.AttributeType.STRING),
                billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
                encryption=dynamodb.TableEncryption.CUSTOMER_MANAGED,
                encryption_key=self.kms_key,
                point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
                    point_in_time_recovery_enabled=True
                ),
                deletion_protection=cfg.deletion_protection,
                removal_policy=cdk.RemovalPolicy.RETAIN,
            )
            for i in range(1, spec.gsi_count + 1):
                table.add_global_secondary_index(
                    index_name=f"GSI{i}",
                    partition_key=dynamodb.Attribute(
                        name=f"GSI{i}PK", type=dynamodb.AttributeType.STRING
                    ),
                    sort_key=dynamodb.Attribute(
                        name=f"GSI{i}SK", type=dynamodb.AttributeType.STRING
                    ),
                    projection_type=dynamodb.ProjectionType.ALL,
                )
            self.tables[spec.short_name] = table
            cdk.CfnOutput(self, f"{spec.short_name.capitalize()}TableName", value=table.table_name)

        # §5.1: Activities is append-only. Lambda roles attach this policy, which
        # allows conditional puts and reads and explicitly denies mutation.
        # BatchWriteItem is denied outright because it can carry DeleteRequests.
        activities = self.tables["activities"]
        activities_arns = [activities.table_arn, f"{activities.table_arn}/index/*"]
        self.activities_append_only_policy = iam.ManagedPolicy(
            self,
            "ActivitiesAppendOnlyPolicy",
            managed_policy_name=f"moche-{cfg.name}-activities-append-only",
            description="Allow append + read on the Activities table; deny update/delete.",
            statements=[
                iam.PolicyStatement(
                    sid="AllowAppendAndRead",
                    effect=iam.Effect.ALLOW,
                    actions=[
                        "dynamodb:PutItem",
                        "dynamodb:GetItem",
                        "dynamodb:Query",
                        "dynamodb:BatchGetItem",
                        "dynamodb:ConditionCheckItem",
                    ],
                    resources=activities_arns,
                ),
                iam.PolicyStatement(
                    sid="DenyMutation",
                    effect=iam.Effect.DENY,
                    actions=[
                        "dynamodb:UpdateItem",
                        "dynamodb:DeleteItem",
                        "dynamodb:BatchWriteItem",
                    ],
                    resources=activities_arns,
                ),
            ],
        )

        cdk.CfnOutput(self, "DataKeyArn", value=self.kms_key.key_arn)
        cdk.CfnOutput(
            self,
            "ActivitiesAppendOnlyPolicyArn",
            value=self.activities_append_only_policy.managed_policy_arn,
        )
