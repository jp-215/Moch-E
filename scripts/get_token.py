"""Print a Cognito ID token for a dev user via SRP (the SPA client's only
flow). For local smoke tests:

    uv run python scripts/get_token.py --email pm@example.com --password ...
"""

import argparse

import boto3
from pycognito import Cognito


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", default="dev")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    args = parser.parse_args()
    if args.env != "dev":
        raise SystemExit("dev only")

    cfn = boto3.Session(region_name="us-east-1").client("cloudformation")
    stack = cfn.describe_stacks(StackName=f"moche-{args.env}-identity")["Stacks"][0]
    outputs = {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}
    user = Cognito(outputs["UserPoolId"], outputs["SpaClientId"], username=args.email)
    user.authenticate(password=args.password)
    print(user.id_token)


if __name__ == "__main__":
    main()
