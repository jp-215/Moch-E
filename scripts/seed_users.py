"""Seed the dev Cognito users (§15): pm@, dev@, biz@example.com.

Usage:
    uv run python scripts/seed_users.py --env dev

Looks up the user pool id from the identity stack's CloudFormation output,
creates each user (admin-create, email verified, temp password emailed is
suppressed — a fixed temp password is set for local demo use) and adds them
to their group. Idempotent: existing users are left alone, group membership
is re-asserted.

Dev only. Refuses to run against staging or prod.
"""

import argparse
import secrets
import string
import sys
from typing import Any

import boto3

SEED_USERS: dict[str, str] = {
    "pm@example.com": "PM",
    "dev@example.com": "DEVELOPER",
    "biz@example.com": "BUSINESS",
}


def temp_password() -> str:
    """A throwaway password satisfying the pool policy; users must change it."""
    alphabet = string.ascii_letters + string.digits
    core = "".join(secrets.choice(alphabet) for _ in range(12))
    return f"Aa1!{core}"


def get_user_pool_id(cfn: Any, env: str) -> str:
    stack = cfn.describe_stacks(StackName=f"moche-{env}-identity")["Stacks"][0]
    for output in stack.get("Outputs", []):
        if output["OutputKey"] == "UserPoolId":
            return str(output["OutputValue"])
    raise SystemExit(f"UserPoolId output not found on moche-{env}-identity")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", default="dev")
    args = parser.parse_args()
    if args.env != "dev":
        sys.exit("Seed users are dev-only (§15). Refusing to run against other envs.")

    session = boto3.Session(region_name="us-east-1")
    cfn = session.client("cloudformation")
    idp = session.client("cognito-idp")
    pool_id = get_user_pool_id(cfn, args.env)

    for email, group in SEED_USERS.items():
        try:
            idp.admin_get_user(UserPoolId=pool_id, Username=email)
            print(f"{email}: already exists")
        except idp.exceptions.UserNotFoundException:
            idp.admin_create_user(
                UserPoolId=pool_id,
                Username=email,
                UserAttributes=[
                    {"Name": "email", "Value": email},
                    {"Name": "email_verified", "Value": "true"},
                ],
                TemporaryPassword=temp_password(),
                MessageAction="SUPPRESS",
            )
            print(f"{email}: created (FORCE_CHANGE_PASSWORD; reset via 'forgot password')")
        idp.admin_add_user_to_group(UserPoolId=pool_id, Username=email, GroupName=group)
        print(f"{email}: in group {group}")


if __name__ == "__main__":
    main()
