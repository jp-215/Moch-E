"""CDK assertions for the data stack (§5.6, §8)."""

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Match, Template

from stacks.config import get_env_config
from stacks.data_stack import TABLE_SPECS, DataStack


def synth(env: str) -> Template:
    app = cdk.App()
    stack = DataStack(app, f"moche-{env}-data", cfg=get_env_config(env))
    return Template.from_stack(stack)


def test_six_tables_exist() -> None:
    template = synth("dev")
    template.resource_count_is("AWS::DynamoDB::Table", 6)
    assert len(TABLE_SPECS) == 6


def test_tables_are_on_demand_pitr_kms_and_retained() -> None:
    template = synth("dev")
    tables = template.find_resources("AWS::DynamoDB::Table")
    for resource in tables.values():
        props = resource["Properties"]
        assert props["BillingMode"] == "PAY_PER_REQUEST"
        assert props["PointInTimeRecoverySpecification"]["PointInTimeRecoveryEnabled"] is True
        assert props["SSESpecification"]["SSEType"] == "KMS"
        assert resource["DeletionPolicy"] == "Retain"
        assert resource["UpdateReplacePolicy"] == "Retain"


@pytest.mark.parametrize(("env", "protected"), [("dev", False), ("staging", True), ("prod", True)])
def test_deletion_protection_per_env(env: str, protected: bool) -> None:
    template = synth(env)
    for resource in template.find_resources("AWS::DynamoDB::Table").values():
        assert resource["Properties"]["DeletionProtectionEnabled"] is protected


def test_gsi_counts_match_brief() -> None:
    template = synth("dev")
    tables = template.find_resources("AWS::DynamoDB::Table")
    by_name = {r["Properties"]["TableName"]: r["Properties"] for r in tables.values()}
    expected = {f"moche-dev-{s.short_name}": s.gsi_count for s in TABLE_SPECS}
    assert expected == {
        "moche-dev-projects": 1,
        "moche-dev-requirements": 2,
        "moche-dev-devtasks": 3,
        "moche-dev-activities": 2,
        "moche-dev-statusreports": 1,
        "moche-dev-sources": 1,
    }
    for table_name, gsi_count in expected.items():
        gsis = by_name[table_name].get("GlobalSecondaryIndexes", [])
        assert len(gsis) == gsi_count, table_name
        assert [g["IndexName"] for g in gsis] == [f"GSI{i}" for i in range(1, gsi_count + 1)]


def test_kms_key_rotation_enabled() -> None:
    template = synth("dev")
    template.has_resource_properties("AWS::KMS::Key", {"EnableKeyRotation": True})


def test_activities_append_only_policy_denies_mutation() -> None:
    template = synth("dev")
    template.has_resource_properties(
        "AWS::IAM::ManagedPolicy",
        {
            "ManagedPolicyName": "moche-dev-activities-append-only",
            "PolicyDocument": {
                "Statement": Match.array_with(
                    [
                        Match.object_like(
                            {
                                "Effect": "Deny",
                                "Action": Match.array_with(
                                    ["dynamodb:UpdateItem", "dynamodb:DeleteItem"]
                                ),
                            }
                        )
                    ]
                )
            },
        },
    )
