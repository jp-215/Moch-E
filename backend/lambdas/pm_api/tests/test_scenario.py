"""End-to-end §15 demo-script flow through the real handlers (moto-backed).

Covers: project + invites, source capture, the full requirement lifecycle
(submit → review → validation → approval), task breakdown and §5.3 rules,
blockers, due-date governance, overrides, verbal validation + confirmation,
change requests with versioning, reports draft→publish→acknowledge, and the
PM views (governance, traceability, health, audit log).
"""

import json
from typing import Any

PM_SUB = "u-pm"


def body_of(result: dict[str, Any]) -> dict[str, Any]:
    return dict(json.loads(result["body"]))


def call(
    invoke: Any,
    make_event: Any,
    method: str,
    path: str,
    *,
    who: dict[str, str],
    body: dict[str, Any] | None = None,
    query: dict[str, str] | None = None,
    expect: int,
) -> dict[str, Any]:
    result = invoke(
        make_event(
            method,
            path,
            sub=who["sub"],
            groups=who["groups"],
            body=json.dumps(body) if body is not None else None,
            query=query,
        )
    )
    assert result["statusCode"] == expect, (
        f"{method} {path} -> {result['statusCode']} (expected {expect}): {result['body'][:400]}"
    )
    return body_of(result) if result.get("body") else {}


def test_full_demo_flow(invoke: Any, invoke_dev: Any, make_event: Any) -> None:
    pm = {"sub": PM_SUB, "groups": "[PM]"}

    # 1. The PM creates Customer Portal v2 (CP2) and invites dev@ and biz@.
    project = call(
        invoke,
        make_event,
        "POST",
        "/pm/projects",
        who=pm,
        expect=201,
        body={"name": "Customer Portal v2", "key": "CP2", "timezone": "America/Los_Angeles"},
    )
    pid = project["projectId"]
    base = f"/projects/{pid}"

    dev_user = call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/members",
        who=pm,
        expect=201,
        body={"email": "dev@example.com", "name": "Dev", "projectRole": "DEVELOPER"},
    )
    biz_user = call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/members",
        who=pm,
        expect=201,
        body={"email": "biz@example.com", "name": "Biz", "projectRole": "BUSINESS"},
    )
    dev = {"sub": dev_user["userId"], "groups": "[DEVELOPER]"}
    biz = {"sub": biz_user["userId"], "groups": "[BUSINESS]"}

    epic = call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/epics",
        who=pm,
        expect=201,
        body={"title": "Self-service billing"},
    )

    # 2. biz captures the Monday sync notes and submits the PDF requirement.
    source = call(
        invoke,
        make_event,
        "POST",
        f"{base}/sources",
        who=biz,
        expect=200,
        body={
            "type": "MEETING_NOTES",
            "title": "Monday business sync",
            "content": "Decision: downloadable invoice PDFs are the top billing priority.",
            "participants": ["biz@example.com", "pm@example.com"],
            "decisions": ["Invoice PDFs are top priority"],
        },
    )
    req = call(
        invoke,
        make_event,
        "POST",
        f"/business{base}/requirements",
        who=biz,
        expect=201,
        body={
            "title": "Customers can download past invoices as PDF",
            "description": "As a customer I can download any past invoice as a PDF.",
            "proposedPriority": "MUST",
            "sourceIds": [source["sourceId"]],
            "submit": True,
        },
    )
    r1 = req["reqKey"]
    assert req["status"] == "SUBMITTED"

    # A requirement without a source is refused.
    call(
        invoke,
        make_event,
        "POST",
        f"/business{base}/requirements",
        who=biz,
        expect=400,
        body={"title": "No source", "description": "x", "sourceIds": [], "submit": True},
    )

    # 3. The PM reviews, adds acceptance criteria, links the epic, sends for validation.
    call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/requirements/{r1}/transition",
        who=pm,
        expect=200,
        body={"action": "start_review", "expectedVersion": 1},
    )
    call(
        invoke,
        make_event,
        "PATCH",
        f"/pm{base}/requirements/{r1}",
        who=pm,
        expect=200,
        body={
            "expectedVersion": 2,
            "acceptanceCriteria": [
                "The PDF matches the invoice shown on screen.",
                "Invoices from the last 24 months are available.",
                "The download starts within 3 seconds.",
            ],
            "priority": "MUST",
            "epicId": epic["epicId"],
        },
    )
    # Optimistic locking: a stale write is a 409.
    call(
        invoke,
        make_event,
        "PATCH",
        f"/pm{base}/requirements/{r1}",
        who=pm,
        expect=409,
        body={"expectedVersion": 1, "title": "stale"},
    )
    call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/requirements/{r1}/transition",
        who=pm,
        expect=200,
        body={"action": "send_for_validation", "expectedVersion": 3},
    )

    # 4. biz approves; v1 becomes the approved baseline.
    approved = call(
        invoke,
        make_event,
        "POST",
        f"/business{base}/requirements/{r1}/validation",
        who=biz,
        expect=200,
        body={"decision": "approve", "expectedVersion": 4},
    )
    assert approved["status"] == "APPROVED"
    assert approved["approvedVersion"] == 1

    # 5. Breakdown: feature + subtask assigned to dev; a second feature on
    #    an unapproved requirement (tax receipts).
    feature = call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/tasks",
        who=pm,
        expect=201,
        body={
            "type": "FEATURE",
            "title": "Invoice PDF download",
            "epicId": epic["epicId"],
            "requirementKeys": [r1],
            "assigneeId": dev_user["userId"],
            "dueDate": "2027-01-05",
        },
    )
    subtask = (
        call(
            invoke,
            make_event,
            "POST",
            f"/dev{base}/tasks",
            who=dev,
            expect=403,
            body={"parentKey": feature["taskKey"], "title": "premature"},
        )
        if False
        else None
    )  # replaced by the explicit checks below
    _ = subtask

    # Developer may create subtasks only under features assigned to them —
    # this one is, so it succeeds through dev-api.
    sub_resp = invoke_dev(
        make_event(
            "POST",
            f"/dev{base}/tasks",
            sub=dev_user["userId"],
            groups="[DEVELOPER]",
            body=json.dumps({"parentKey": feature["taskKey"], "title": "PDF template"}),
        )
    )
    assert sub_resp["statusCode"] == 201, sub_resp["body"]
    sub_key = json.loads(sub_resp["body"])["taskKey"]

    unapproved_req = call(
        invoke,
        make_event,
        "POST",
        f"/business{base}/requirements",
        who=biz,
        expect=201,
        body={
            "title": "Customers can download tax receipts",
            "description": "Tax receipts as PDFs.",
            "sourceIds": [source["sourceId"]],
            "submit": True,
        },
    )
    tax_feature = call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/tasks",
        who=pm,
        expect=201,
        body={
            "type": "FEATURE",
            "title": "Tax receipts",
            "epicId": epic["epicId"],
            "requirementKeys": [unapproved_req["reqKey"]],
            "assigneeId": dev_user["userId"],
        },
    )

    def dev_call(
        method: str, path: str, body: dict[str, Any] | None, expect: int
    ) -> dict[str, Any]:
        result = invoke_dev(
            make_event(
                method,
                path,
                sub=dev_user["userId"],
                groups="[DEVELOPER]",
                body=json.dumps(body) if body is not None else None,
            )
        )
        assert result["statusCode"] == expect, f"{path}: {result['body'][:300]}"
        return json.loads(result["body"]) if result.get("body") else {}

    # 6. §5.3: PM moves BACKLOG→TODO; dev starts the traced subtask; the
    #    requirement flips to IN_DEVELOPMENT; the untraced one is refused 409.
    call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/tasks/{sub_key}/override",
        who=pm,
        expect=200,
        body={"toStatus": "TODO", "reason": "groom into sprint", "expectedVersion": 1},
    )
    dev_call("POST", f"/dev{base}/tasks/{sub_key}/transition", {"toStatus": "IN_PROGRESS"}, 200)
    tracker = call(invoke, make_event, "GET", f"/business{base}/requirements", who=biz, expect=200)
    r1_row = next(r for r in tracker["requirements"] if r["reqKey"] == r1)
    assert r1_row["status"] == "IN_DEVELOPMENT"

    call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/tasks/{tax_feature['taskKey']}/override",
        who=pm,
        expect=200,
        body={"toStatus": "TODO", "reason": "groom", "expectedVersion": 1},
    )
    refused = invoke_dev(
        make_event(
            "POST",
            f"/dev{base}/tasks/{tax_feature['taskKey']}/transition",
            sub=dev_user["userId"],
            groups="[DEVELOPER]",
            body=json.dumps({"toStatus": "IN_PROGRESS"}),
        )
    )
    assert refused["statusCode"] == 409
    assert "approved" in json.loads(refused["body"])["detail"]

    # 7. Blocker: task becomes BLOCKED, resolving restores the status.
    blocker = dev_call(
        "POST",
        f"/dev{base}/tasks/{sub_key}/blockers",
        {
            "description": "Payment provider sandbox credentials not issued",
            "severity": "HIGH",
            "neededFrom": "EXTERNAL",
        },
        201,
    )
    detail = dev_call("GET", f"/dev{base}/tasks/{sub_key}", None, 200)
    assert detail["task"]["status"] == "BLOCKED"
    dev_call(
        "POST",
        f"/dev{base}/tasks/{sub_key}/blockers/{blocker['blockerId']}/resolve",
        {"resolution": "Credentials issued."},
        200,
    )
    detail = dev_call("GET", f"/dev{base}/tasks/{sub_key}", None, 200)
    assert detail["task"]["status"] == "IN_PROGRESS"

    # 8. Due date slips 7 days with a reason; history is kept.
    call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/tasks/{feature['taskKey']}/due-date",
        who=pm,
        expect=200,
        body={
            "dueDate": "2027-01-12",
            "reason": "Waiting on payment provider sandbox access.",
            "expectedVersion": 1,
        },
    )
    call(  # reason required
        invoke,
        make_event,
        "POST",
        f"/pm{base}/tasks/{feature['taskKey']}/due-date",
        who=pm,
        expect=400,
        body={"dueDate": "2027-01-13", "reason": " ", "expectedVersion": 2},
    )

    # 9. PR link + to review; DONE needs merged PRs or a PM override.
    dev_call(
        "POST",
        f"/dev{base}/tasks/{sub_key}/links",
        {
            "kind": "pr",
            "url": "https://github.com/x/y/pull/1",
            "title": "CP2 invoice PDF template",
            "openedAt": "2026-12-13T00:00:00Z",
        },
        201,
    )
    dev_call("POST", f"/dev{base}/tasks/{sub_key}/transition", {"toStatus": "IN_REVIEW"}, 200)
    refused_done = invoke_dev(
        make_event(
            "POST",
            f"/dev{base}/tasks/{sub_key}/transition",
            sub=dev_user["userId"],
            groups="[DEVELOPER]",
            body=json.dumps({"toStatus": "DONE"}),
        )
    )
    assert refused_done["statusCode"] == 409
    call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/tasks/{sub_key}/override",
        who=pm,
        expect=200,
        body={"toStatus": "DONE", "reason": "Verified manually in the sandbox."},
    )

    # 10. Verbal validation of the refunds scope + in-app confirmation.
    refunds = call(
        invoke,
        make_event,
        "POST",
        f"/business{base}/requirements",
        who=biz,
        expect=201,
        body={
            "title": "Customers can request a refund",
            "description": "Refund request flow.",
            "sourceIds": [source["sourceId"]],
            "submit": True,
        },
    )
    rk = refunds["reqKey"]
    call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/requirements/{rk}/transition",
        who=pm,
        expect=200,
        body={"action": "start_review", "expectedVersion": 1},
    )
    call(
        invoke,
        make_event,
        "PATCH",
        f"/pm{base}/requirements/{rk}",
        who=pm,
        expect=200,
        body={
            "expectedVersion": 2,
            "acceptanceCriteria": ["Refunds within 30 days"],
            "priority": "SHOULD",
            "epicId": epic["epicId"],
        },
    )
    call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/requirements/{rk}/transition",
        who=pm,
        expect=200,
        body={"action": "send_for_validation", "expectedVersion": 3},
    )
    verbal = call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/requirements/{rk}/verbal-validation",
        who=pm,
        expect=200,
        body={
            "who": "Business lead",
            "where": "Thursday call",
            "note": "Verbally approved the refunds scope.",
            "businessUserId": biz_user["userId"],
            "expectedVersion": 4,
        },
    )
    assert verbal["status"] == "APPROVED"
    assert verbal["validationMethod"] == "VERBAL"
    call(
        invoke,
        make_event,
        "POST",
        f"/business{base}/requirements/{rk}/confirm-verbal",
        who=biz,
        expect=200,
        body={},
    )

    # 11. Change request on the approved PDF requirement → v2.
    call(
        invoke,
        make_event,
        "POST",
        f"/business{base}/requirements/{r1}/change-requests",
        who=biz,
        expect=201,
        body={
            "description": "Include the company VAT number on the PDF.",
            "reason": "Finance compliance.",
        },
    )
    tracker = call(invoke, make_event, "GET", f"/business{base}/requirements", who=biz, expect=200)
    r1_row = next(r for r in tracker["requirements"] if r["reqKey"] == r1)
    assert r1_row["changePending"] is True
    assert r1_row["status"] == "IN_REVIEW"
    # Linked tasks show scope change pending? (set via requirement flag read in task detail)
    call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/requirements/{r1}/transition",
        who=pm,
        expect=200,
        body={"action": "send_for_validation", "expectedVersion": r1_row["version"]},
    )
    v2 = call(
        invoke,
        make_event,
        "POST",
        f"/business{base}/requirements/{r1}/validation",
        who=biz,
        expect=200,
        body={"decision": "approve"},
    )
    assert v2["approvedVersion"] == 2
    assert v2["changePending"] is False
    assert v2["status"] == "IN_DEVELOPMENT"  # baseline restored

    # 12. Report: draft (deterministic template) → publish → acknowledge.
    report = call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/reports",
        who=pm,
        expect=201,
        body={},
    )
    assert set(report["content"]) >= {
        "shipped",
        "inProgress",
        "yetToShip",
        "blocked",
        "atRisk",
        "deadlineChanges",
        "requirementChanges",
        "decisions",
        "asks",
    }
    call(
        invoke,
        make_event,
        "POST",
        f"/pm{base}/reports/{report['reportId']}/publish",
        who=pm,
        expect=200,
        body={"expectedVersion": 1},
    )
    call(
        invoke,
        make_event,
        "POST",
        f"/business{base}/reports/{report['reportId']}/acknowledge",
        who=biz,
        expect=200,
        body={"comment": "Thanks."},
    )
    biz_reports = call(invoke, make_event, "GET", f"/business{base}/reports", who=biz, expect=200)
    assert biz_reports["reports"][0]["acknowledgedByMe"] is True

    # 13. PM views.
    governance = call(invoke, make_event, "GET", f"/pm{base}/governance", who=pm, expect=200)
    assert governance["recentOverrides"], "overrides must appear in the queue"
    assert governance["recentDeadlineChanges"]
    trace = call(invoke, make_event, "GET", f"/pm{base}/traceability", who=pm, expect=200)
    r1_trace = next(r for r in trace["requirements"] if r["reqKey"] == r1)
    assert [v["versionNumber"] for v in r1_trace["versions"]] == [1, 2]
    task_keys = {t["taskKey"] for t in r1_trace["tasks"]}
    assert feature["taskKey"] in task_keys and sub_key in task_keys
    health = call(invoke, make_event, "GET", f"/pm{base}/health", who=pm, expect=200)
    assert "rag" in health
    status_view = call(invoke, make_event, "GET", f"{base}/status", who=pm, expect=200)
    assert status_view["recentDeadlineChanges"], "the business sees the slip and its reason"

    # 14. Audit log scoping (§4 row 25).
    pm_log = call(invoke, make_event, "GET", f"{base}/activities", who=pm, expect=200)
    assert len(pm_log["activities"]) >= 20
    dev_log = call(invoke, make_event, "GET", f"{base}/activities", who=dev, expect=200)
    assert dev_log["activities"], "developers see their own tasks' history"
    assert all(a["entity"]["type"] == "TASK" for a in dev_log["activities"])
    biz_log = call(invoke, make_event, "GET", f"{base}/activities", who=biz, expect=200)
    assert all(a["entity"]["type"] == "REQUIREMENT" for a in biz_log["activities"])

    # 15. Pending actions for the business are empty again (all handled).
    actions = call(invoke, make_event, "GET", f"{base}/pending-actions", who=biz, expect=200)
    assert actions["actions"] == []


def test_dev_api_role_gate(invoke_dev: Any, make_event: Any) -> None:
    result = invoke_dev(make_event("GET", "/dev/tasks", groups="[BUSINESS]"))
    assert result["statusCode"] == 403
    assert result["multiValueHeaders"]["Content-Type"] == ["application/problem+json"]
