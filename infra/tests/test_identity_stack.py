"""CDK assertions for the identity stack (§5.6, §7)."""

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Template

from stacks.config import get_env_config
from stacks.identity_stack import IdentityStack


def synth(env: str) -> Template:
    app = cdk.App()
    stack = IdentityStack(app, f"moche-{env}-identity", cfg=get_env_config(env))
    return Template.from_stack(stack)


def test_pool_is_invite_only_with_strong_passwords() -> None:
    template = synth("dev")
    template.has_resource_properties(
        "AWS::Cognito::UserPool",
        {
            "AdminCreateUserConfig": {"AllowAdminCreateUserOnly": True},
            "UsernameAttributes": ["email"],
            "Policies": {
                "PasswordPolicy": {
                    "MinimumLength": 12,
                    "RequireLowercase": True,
                    "RequireUppercase": True,
                    "RequireNumbers": True,
                    "RequireSymbols": True,
                }
            },
        },
    )


@pytest.mark.parametrize(("env", "mfa"), [("dev", "OPTIONAL"), ("prod", "ON")])
def test_totp_mfa_per_env(env: str, mfa: str) -> None:
    template = synth(env)
    template.has_resource_properties(
        "AWS::Cognito::UserPool",
        {"MfaConfiguration": mfa, "EnabledMfas": ["SOFTWARE_TOKEN_MFA"]},
    )


def test_three_role_groups() -> None:
    template = synth("dev")
    template.resource_count_is("AWS::Cognito::UserPoolGroup", 3)
    groups = template.find_resources("AWS::Cognito::UserPoolGroup")
    names = {r["Properties"]["GroupName"] for r in groups.values()}
    assert names == {"PM", "DEVELOPER", "BUSINESS"}


def test_spa_client_srp_no_secret_token_lifetimes() -> None:
    template = synth("dev")
    template.has_resource_properties(
        "AWS::Cognito::UserPoolClient",
        {
            "ExplicitAuthFlows": [
                "ALLOW_USER_SRP_AUTH",
                "ALLOW_REFRESH_TOKEN_AUTH",
            ],
            "AccessTokenValidity": 60,
            "IdTokenValidity": 60,
            "RefreshTokenValidity": 43200,
            "TokenValidityUnits": {
                "AccessToken": "minutes",
                "IdToken": "minutes",
                "RefreshToken": "minutes",
            },
            "PreventUserExistenceErrors": "ENABLED",
        },
    )
    clients = template.find_resources("AWS::Cognito::UserPoolClient")
    for resource in clients.values():
        assert "GenerateSecret" not in resource["Properties"] or (
            resource["Properties"]["GenerateSecret"] is False
        )
