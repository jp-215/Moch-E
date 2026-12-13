"""event-processor Lambda (§9.2): SQS consumer for GitHub webhooks and the
daily digest.

GitHub messages carry the raw body plus the X-Hub-Signature-256 and
X-GitHub-Event headers as SQS message attributes. The HMAC is verified before
anything else; invalid messages are dropped and counted in a metric.
"""

import hashlib
import hmac
import json
import os
import re
from datetime import UTC, datetime
from functools import cache
from typing import Any

import boto3
from aws_lambda_powertools import Logger, Metrics, Tracer
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext
from moche_common.activities import new_activity_item
from moche_common.constants import (
    ActivityType,
    ActorType,
    ReportType,
    TaskStatus,
)
from moche_common.insights import build_report_content, gather_snapshot, task_traces_to_approved
from moche_common.problems import ProblemError
from moche_common.repo_activities import ActivitiesRepository
from moche_common.repo_reports import ReportsRepository
from moche_common.repo_requirements import RequirementsRepository
from moche_common.repo_tasks import TasksRepository
from moche_common.repositories import ProjectsRepository

logger = Logger(service="event-processor")
tracer = Tracer(service="event-processor")
metrics = Metrics(namespace="MochE", service="event-processor")

TASK_KEY_RE = re.compile(r"\b([A-Z][A-Z0-9]{1,5}-\d+)\b")


@cache
def repos() -> dict[str, Any]:
    db = boto3.resource("dynamodb")
    activities_table = os.environ["ACTIVITIES_TABLE"]
    return {
        "projects": ProjectsRepository(db, os.environ["PROJECTS_TABLE"], activities_table),
        "requirements": RequirementsRepository(
            db, os.environ["REQUIREMENTS_TABLE"], activities_table
        ),
        "tasks": TasksRepository(db, os.environ["DEVTASKS_TABLE"], activities_table),
        "reports": ReportsRepository(db, os.environ["STATUSREPORTS_TABLE"], activities_table),
        "activities": ActivitiesRepository(db, activities_table),
    }


@cache
def webhook_secret() -> str:
    """From env in tests/dev; from Secrets Manager in deployed envs."""
    direct = os.environ.get("GITHUB_WEBHOOK_SECRET")
    if direct:
        return direct
    arn = os.environ["GITHUB_SECRET_ARN"]
    client = boto3.client("secretsmanager")
    value = client.get_secret_value(SecretId=arn)["SecretString"]
    try:
        return str(json.loads(value).get("webhookSecret", value))
    except json.JSONDecodeError:
        return str(value)


def verify_signature(raw_body: str, signature_header: str) -> bool:
    if not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(webhook_secret().encode(), raw_body.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature_header.removeprefix("sha256="), expected)


@cache
def _project_id_for_key(project_key: str) -> str | None:
    """PROJECTKEY#<key> lock item maps a task key prefix to its project."""
    db = boto3.resource("dynamodb")
    table = db.Table(os.environ["PROJECTS_TABLE"])
    item = table.get_item(Key={"PK": f"PROJECTKEY#{project_key}", "SK": "META"}).get("Item")
    return str(item["projectId"]) if item else None


def extract_task_refs(*texts: str | None) -> list[tuple[str, str]]:
    """(projectId, taskKey) pairs parsed from branch names, titles, messages."""
    refs: list[tuple[str, str]] = []
    seen = set()
    for text in texts:
        for match in TASK_KEY_RE.findall(text or ""):
            if match in seen:
                continue
            seen.add(match)
            project_id = _project_id_for_key(match.split("-")[0])
            if project_id:
                refs.append((project_id, match))
    return refs


# ------------------------------------------------------------- github events


def _github_activity(
    project_id: str,
    task_key: str,
    activity_type: ActivityType,
    summary: str,
    after: dict[str, Any] | None = None,
) -> None:
    repos()["activities"].append(
        new_activity_item(
            project_id=project_id,
            activity_type=activity_type,
            actor_id="github",
            actor_role=None,
            actor_type=ActorType.GITHUB,
            entity_type="TASK",
            entity_id=task_key,
            summary=summary,
            after=after,
        )
    )


def _touch(project_id: str, task_key: str) -> None:
    tasks: TasksRepository = repos()["tasks"]
    task = tasks.get(project_id, task_key)
    if task is None:
        return
    tasks._table.update_item(
        Key={"PK": task["PK"], "SK": task["SK"]},
        UpdateExpression="SET lastActivityAt = :now",
        ExpressionAttributeValues={":now": datetime.now(UTC).isoformat()},
    )


def handle_push(payload: dict[str, Any]) -> None:
    branch = str(payload.get("ref", "")).removeprefix("refs/heads/")
    for commit in payload.get("commits", []):
        refs = extract_task_refs(commit.get("message"), branch)
        for project_id, task_key in refs:
            _github_activity(
                project_id,
                task_key,
                ActivityType.GITHUB_COMMIT_PUSHED,
                f"Commit on {task_key}: {str(commit.get('message', '')).splitlines()[0][:120]}",
                after={"sha": commit.get("id"), "url": commit.get("url")},
            )
            _touch(project_id, task_key)


def _update_pr_on_task(
    project_id: str, task_key: str, pr_url: str, pr_fields: dict[str, Any]
) -> dict[str, Any] | None:
    """Merge fields into the task's PR link entry (adds it if missing)."""
    tasks: TasksRepository = repos()["tasks"]
    task = tasks.get(project_id, task_key)
    if task is None:
        return None
    links = {k: list(v) for k, v in (task.get("links") or {}).items()}
    prs = links.setdefault("prs", [])
    entry = next((p for p in prs if p.get("url") == pr_url), None)
    if entry is None:
        entry = {"url": pr_url}
        prs.append(entry)
    entry.update(pr_fields)
    tasks._table.update_item(
        Key={"PK": task["PK"], "SK": task["SK"]},
        UpdateExpression="SET links = :links, lastActivityAt = :now",
        ExpressionAttributeValues={":links": links, ":now": datetime.now(UTC).isoformat()},
    )
    task["links"] = links
    return task


def _auto_transition(project_id: str, task_key: str, target: TaskStatus) -> None:
    tasks: TasksRepository = repos()["tasks"]
    projects: ProjectsRepository = repos()["projects"]
    requirements: RequirementsRepository = repos()["requirements"]
    snapshot = gather_snapshot(projects, requirements, tasks, project_id)
    task = tasks.get(project_id, task_key)
    if task is None:
        return
    try:
        tasks.transition(
            project_id=project_id,
            task_key=task_key,
            target=target,
            actor_id="github",
            actor_role=None,
            actor_type=ActorType.GITHUB,
            traces_to_approved=task_traces_to_approved(task, snapshot),
        )
    except ProblemError as error:
        logger.info(
            "auto transition skipped", task=task_key, target=target.value, detail=error.detail
        )


def handle_pull_request(payload: dict[str, Any]) -> None:
    action = payload.get("action")
    pr = payload.get("pull_request") or {}
    url = str(pr.get("html_url", ""))
    title = str(pr.get("title", ""))
    branch = str((pr.get("head") or {}).get("ref", ""))
    refs = extract_task_refs(title, branch)

    for project_id, task_key in refs:
        if action == "opened":
            task = _update_pr_on_task(
                project_id,
                task_key,
                url,
                {"title": title, "openedAt": pr.get("created_at"), "state": "open"},
            )
            _github_activity(
                project_id,
                task_key,
                ActivityType.GITHUB_PR_OPENED,
                f"PR opened for {task_key}: {title}",
                after={"url": url},
            )
            if task and task.get("status") == TaskStatus.IN_PROGRESS.value:
                _auto_transition(project_id, task_key, TaskStatus.IN_REVIEW)

        elif action == "closed" and pr.get("merged"):
            task = _update_pr_on_task(
                project_id,
                task_key,
                url,
                {"mergedAt": pr.get("merged_at"), "state": "merged"},
            )
            _github_activity(
                project_id,
                task_key,
                ActivityType.GITHUB_PR_MERGED,
                f"PR merged for {task_key}: {title}",
                after={"url": url},
            )
            if task and task.get("status") == TaskStatus.IN_REVIEW.value:
                prs = (task.get("links") or {}).get("prs") or []
                if prs and all(p.get("mergedAt") for p in prs):
                    _auto_transition(project_id, task_key, TaskStatus.DONE)

        elif action == "closed":
            _update_pr_on_task(project_id, task_key, url, {"state": "closed"})
            _github_activity(
                project_id,
                task_key,
                ActivityType.GITHUB_PR_CLOSED,
                f"PR closed without merge for {task_key}: {title}",
                after={"url": url},
            )


def handle_pull_request_review(payload: dict[str, Any]) -> None:
    pr = payload.get("pull_request") or {}
    review = payload.get("review") or {}
    url = str(pr.get("html_url", ""))
    refs = extract_task_refs(str(pr.get("title", "")), str((pr.get("head") or {}).get("ref", "")))
    for project_id, task_key in refs:
        _update_pr_on_task(project_id, task_key, url, {"reviewedAt": review.get("submitted_at")})
        _github_activity(
            project_id,
            task_key,
            ActivityType.GITHUB_PR_REVIEW_SUBMITTED,
            f"PR review ({review.get('state')}) on {task_key}.",
            after={"url": url},
        )


GITHUB_HANDLERS = {
    "push": handle_push,
    "pull_request": handle_pull_request,
    "pull_request_review": handle_pull_request_review,
}


# -------------------------------------------------------------- daily digest


def run_daily_digest() -> int:
    """Health scan + a DAILY draft StatusReport per project (§9.2)."""
    projects: ProjectsRepository = repos()["projects"]
    scan = projects._projects.scan(
        FilterExpression="SK = :meta AND begins_with(PK, :p)",
        ExpressionAttributeValues={":meta": "META", ":p": "PROJECT#"},
    )
    drafted = 0
    for meta in scan.get("Items", []):
        project_id = str(meta["projectId"])
        snapshot = gather_snapshot(projects, repos()["requirements"], repos()["tasks"], project_id)
        content = build_report_content(snapshot)
        reports: ReportsRepository = repos()["reports"]
        today = snapshot.now.date().isoformat()
        reports.draft(
            project_id=project_id,
            report_type=ReportType.DAILY,
            period_start=today,
            period_end=today,
            content=content,
            generated_by="system",
            actor_type=ActorType.SYSTEM,
            supersedes=None,
            request_id=None,
        )
        drafted += 1
    return drafted


# -------------------------------------------------------------------- entry


def process_record(record: dict[str, Any]) -> None:
    attributes = record.get("messageAttributes") or {}
    body = record.get("body", "")

    if "event" in attributes:  # GitHub webhook
        signature = (attributes.get("signature") or {}).get("stringValue", "")
        event_name = (attributes.get("event") or {}).get("stringValue", "")
        if not verify_signature(body, signature):
            metrics.add_metric(name="InvalidWebhookSignature", unit=MetricUnit.Count, value=1)
            logger.warning("invalid webhook signature dropped", event=event_name)
            return
        handler = GITHUB_HANDLERS.get(event_name)
        if handler is None:
            logger.info("ignored github event", event=event_name)
            return
        handler(json.loads(body))
        return

    try:
        message = json.loads(body)
    except json.JSONDecodeError:
        logger.warning("unparseable message dropped")
        return
    if message.get("kind") == "daily_digest":
        drafted = run_daily_digest()
        metrics.add_metric(name="DigestReportsDrafted", unit=MetricUnit.Count, value=drafted)
    else:
        logger.info("ignored message", kind=message.get("kind"))


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler
@metrics.log_metrics(capture_cold_start_metric=False, raise_on_empty_metrics=False)
def lambda_handler(event: dict[str, Any], context: LambdaContext) -> None:
    for record in event.get("Records", []):
        process_record(record)
