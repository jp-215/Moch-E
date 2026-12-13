"""Seed the dev environment with the §15 demo data for project CP2.

    uv run python scripts/seed.py --env dev

Dev-only and one-shot: refuses to run if project key CP2 already exists.
Walks the real repositories (not raw puts) so every step lands in the
Activities audit trail exactly like production traffic.
"""

import argparse
import sys
from typing import Any

import boto3
from moche_common.constants import ActorType, Role, SourceType, TaskStatus, TaskType
from moche_common.repo_requirements import RequirementsRepository
from moche_common.repo_sources import SourcesRepository
from moche_common.repo_tasks import TasksRepository
from moche_common.repositories import ProjectsRepository

REGION = "us-east-1"
SEED_EMAILS = {"pm": "pm@example.com", "dev": "dev@example.com", "biz": "biz@example.com"}


def cognito_sub(idp: Any, pool_id: str, email: str) -> str:
    user = idp.admin_get_user(UserPoolId=pool_id, Username=email)
    attrs = {a["Name"]: a["Value"] for a in user["UserAttributes"]}
    return str(attrs["sub"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", default="dev")
    args = parser.parse_args()
    if args.env != "dev":
        sys.exit("Seed data is dev-only (§15).")
    env = args.env

    session = boto3.Session(region_name=REGION)
    db = session.resource("dynamodb")
    idp = session.client("cognito-idp")
    cfn = session.client("cloudformation")

    stack = cfn.describe_stacks(StackName=f"moche-{env}-identity")["Stacks"][0]
    pool_id = next(o["OutputValue"] for o in stack["Outputs"] if o["OutputKey"] == "UserPoolId")
    users = {k: cognito_sub(idp, pool_id, v) for k, v in SEED_EMAILS.items()}

    def table(short: str) -> str:
        return f"moche-{env}-{short}"

    projects = ProjectsRepository(db, table("projects"), table("activities"))
    requirements = RequirementsRepository(db, table("requirements"), table("activities"))
    tasks = TasksRepository(db, table("devtasks"), table("activities"))
    sources = SourcesRepository(db, table("sources"), table("activities"))

    if db.Table(table("projects")).get_item(Key={"PK": "PROJECTKEY#CP2", "SK": "META"}).get("Item"):
        sys.exit("Project CP2 already exists — seed is one-shot. Nothing to do.")

    print("Creating project CP2 ...")
    project = projects.create_project(
        name="Customer Portal v2",
        key="CP2",
        description="Self-service portal for customers.",
        timezone="America/Los_Angeles",
        creator_id=users["pm"],
        creator_email=SEED_EMAILS["pm"],
        creator_name="PM",
        request_id="seed",
    )
    pid = str(project["projectId"])
    projects.add_member(
        project_id=pid,
        user_id=users["dev"],
        email=SEED_EMAILS["dev"],
        name="Dev",
        project_role=Role.DEVELOPER,
        invited_by_id=users["pm"],
        invited_by_role=Role.PM,
        request_id="seed",
    )
    projects.add_member(
        project_id=pid,
        user_id=users["biz"],
        email=SEED_EMAILS["biz"],
        name="Biz",
        project_role=Role.BUSINESS,
        invited_by_id=users["pm"],
        invited_by_role=Role.PM,
        request_id="seed",
    )
    epic = projects.create_epic(
        project_id=pid,
        title="Self-service billing",
        description="Customers manage billing end to end.",
        target_date="2027-02-28",
        owner_id=users["pm"],
        actor_id=users["pm"],
        request_id="seed",
    )
    epic_id = str(epic["epicId"])

    print("Capturing sources ...")
    monday = sources.capture(
        project_id=pid,
        source_type=SourceType.MEETING_NOTES,
        title="Monday business sync",
        occurred_at=None,
        content="Decision: downloadable invoice PDFs are the top billing priority.",
        participants=[SEED_EMAILS["pm"], SEED_EMAILS["biz"]],
        decisions=["Invoice PDFs are the top billing priority"],
        action_items=[],
        fields={},
        supersedes=None,
        captured_by=users["pm"],
        captured_by_role=Role.PM,
        request_id="seed",
    )
    refunds_email = sources.capture(
        project_id=pid,
        source_type=SourceType.EMAIL,
        title="Refunds policy email from the business",
        occurred_at=None,
        content="From: biz@example.com\nSubject: Refunds\nWe need self-service refunds "
        "within 30 days of purchase.",
        participants=[SEED_EMAILS["biz"]],
        decisions=[],
        action_items=[],
        fields={
            "from": SEED_EMAILS["biz"],
            "subject": "Refunds",
        },
        supersedes=None,
        captured_by=users["biz"],
        captured_by_role=Role.BUSINESS,
        request_id="seed",
    )
    sources.capture(
        project_id=pid,
        source_type=SourceType.CHAT_EXCERPT,
        title="#billing-dev on PDF libraries",
        occurred_at=None,
        content="dev: weasyprint vs reportlab? pm: whichever renders the invoice "
        "template pixel-perfect.",
        participants=[SEED_EMAILS["dev"], SEED_EMAILS["pm"]],
        decisions=[],
        action_items=[],
        fields={"channel": "#billing-dev"},
        supersedes=None,
        captured_by=users["dev"],
        captured_by_role=Role.DEVELOPER,
        request_id="seed",
    )
    monday_id = str(monday["sourceId"])

    def make_requirement(title: str, description: str, source_id: str) -> str:
        number = projects.next_counter(pid, "reqCounter")
        key = f"CP2-R{number}"
        requirements.create(
            project_id=pid,
            req_key=key,
            title=title,
            description=description,
            proposed_priority="MUST",
            source_ids=[source_id],
            author_id=users["biz"],
            author_role=Role.BUSINESS,
            business_owner_id=users["biz"],
            submit_now=True,
            request_id="seed",
        )
        return key

    def approve(key: str, criteria: list[str]) -> None:
        requirements.transition(
            project_id=pid,
            req_key=key,
            action="start_review",
            actor_id=users["pm"],
            actor_role=Role.PM,
            request_id="seed",
        )
        req = requirements.require(pid, key)
        requirements.update_fields(
            project_id=pid,
            req_key=key,
            sets={
                "acceptanceCriteria": criteria,
                "priority": "MUST",
                "epicId": epic_id,
                "GSI2PK": f"EPIC#{epic_id}",
                "GSI2SK": f"REQ#{key}",
            },
            expected_version=int(req["version"]),
            actor_id=users["pm"],
            actor_role=Role.PM,
            before={},
            request_id="seed",
        )
        requirements.transition(
            project_id=pid,
            req_key=key,
            action="send_for_validation",
            actor_id=users["pm"],
            actor_role=Role.PM,
            request_id="seed",
        )
        requirements.transition(
            project_id=pid,
            req_key=key,
            action="approve",
            actor_id=users["biz"],
            actor_role=Role.BUSINESS,
            request_id="seed",
        )

    def shipped_feature(req_key: str, title: str) -> str:
        number = projects.next_counter(pid, "taskCounter")
        task_key = f"CP2-{number}"
        tasks.create(
            project_id=pid,
            task_key=task_key,
            task_type=TaskType.FEATURE,
            title=title,
            description="",
            parent_key=None,
            epic_id=epic_id,
            requirement_keys=[req_key],
            assignee_id=users["dev"],
            priority="HIGH",
            estimate="3d",
            due_date=None,
            actor_id=users["pm"],
            actor_role=Role.PM,
            request_id="seed",
        )
        tasks.transition(
            project_id=pid,
            task_key=task_key,
            target=TaskStatus.TODO,
            actor_id=users["pm"],
            actor_role=Role.PM,
            traces_to_approved=True,
            request_id="seed",
        )
        tasks.transition(
            project_id=pid,
            task_key=task_key,
            target=TaskStatus.IN_PROGRESS,
            actor_id=users["dev"],
            actor_role=Role.DEVELOPER,
            traces_to_approved=True,
            request_id="seed",
        )
        requirements.transition(
            project_id=pid,
            req_key=req_key,
            action="start_development",
            actor_id="system",
            actor_role=None,
            actor_type=ActorType.SYSTEM,
            request_id="seed",
        )
        tasks.transition(
            project_id=pid,
            task_key=task_key,
            target=TaskStatus.IN_REVIEW,
            actor_id=users["dev"],
            actor_role=Role.DEVELOPER,
            traces_to_approved=True,
            request_id="seed",
        )
        tasks.transition(
            project_id=pid,
            task_key=task_key,
            target=TaskStatus.DONE,
            actor_id=users["pm"],
            actor_role=Role.PM,
            traces_to_approved=True,
            is_override=True,
            reason="Shipped before GitHub integration was connected.",
            request_id="seed",
        )
        requirements.transition(
            project_id=pid,
            req_key=req_key,
            action="mark_shipped",
            actor_id=users["pm"],
            actor_role=Role.PM,
            request_id="seed",
        )
        return task_key

    print("CP2-R1 invoice list (SHIPPED) ...")
    r1 = make_requirement(
        "Customers can see a list of their invoices",
        "Signed-in customers see their invoice history.",
        monday_id,
    )
    approve(r1, ["Invoices are listed newest first", "Amounts match the billing system"])
    shipped_feature(r1, "Invoice list")

    print("CP2-R2 payment method update (SHIPPED) ...")
    r2 = make_requirement(
        "Customers can update their payment method",
        "Customers replace an expired card without contacting support.",
        monday_id,
    )
    approve(r2, ["New card is validated with the payment provider"])
    shipped_feature(r2, "Payment method update")

    # R3 is created live during the demo: the counter sits at 2, so the next
    # counter-issued key is CP2-R3. R4/R5 below are hardcoded; the create
    # routes retry past taken keys, so later counter keys skip them.

    print("CP2-R4 refunds (PENDING_VALIDATION) ...")
    r4 = "CP2-R4"
    requirements.create(
        project_id=pid,
        req_key=r4,
        title="Customers can request a refund",
        description="Self-service refunds within 30 days.",
        proposed_priority="SHOULD",
        source_ids=[str(refunds_email["sourceId"])],
        author_id=users["biz"],
        author_role=Role.BUSINESS,
        business_owner_id=users["biz"],
        submit_now=True,
        request_id="seed",
    )
    requirements.transition(
        project_id=pid,
        req_key=r4,
        action="start_review",
        actor_id=users["pm"],
        actor_role=Role.PM,
        request_id="seed",
    )
    req = requirements.require(pid, r4)
    requirements.update_fields(
        project_id=pid,
        req_key=r4,
        sets={
            "acceptanceCriteria": ["Refunds allowed within 30 days of purchase"],
            "priority": "SHOULD",
            "epicId": epic_id,
            "GSI2PK": f"EPIC#{epic_id}",
            "GSI2SK": f"REQ#{r4}",
        },
        expected_version=int(req["version"]),
        actor_id=users["pm"],
        actor_role=Role.PM,
        before={},
        request_id="seed",
    )
    requirements.transition(
        project_id=pid,
        req_key=r4,
        action="send_for_validation",
        actor_id=users["pm"],
        actor_role=Role.PM,
        request_id="seed",
    )

    print("CP2-R5 tax receipts (SUBMITTED, waiting in the inbox) ...")
    r5 = "CP2-R5"
    requirements.create(
        project_id=pid,
        req_key=r5,
        title="Customers can download tax receipts",
        description="Tax receipts as PDFs for finance teams.",
        proposed_priority="COULD",
        source_ids=[monday_id],
        author_id=users["biz"],
        author_role=Role.BUSINESS,
        business_owner_id=users["biz"],
        submit_now=True,
        request_id="seed",
    )

    print(
        f"\nSeeded project {pid} (CP2): R1/R2 shipped, R4 pending validation, "
        f"R5 in the inbox. R3 is created live in the demo."
    )


if __name__ == "__main__":
    main()
