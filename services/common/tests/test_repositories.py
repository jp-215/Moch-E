"""ProjectsRepository against moto: memberships + transactional activities."""

from collections.abc import Iterator
from typing import Any

import boto3
import pytest
from moche_common.constants import Role
from moche_common.problems import ProblemError
from moche_common.repositories import ProjectsRepository
from moto import mock_aws

PROJECTS = "moche-test-projects"
ACTIVITIES = "moche-test-activities"


@pytest.fixture()
def repo() -> Iterator[ProjectsRepository]:
    with mock_aws():
        db = boto3.resource("dynamodb", region_name="us-east-1")
        for name, gsis in ((PROJECTS, 1), (ACTIVITIES, 2)):
            db.create_table(
                TableName=name,
                KeySchema=[
                    {"AttributeName": "PK", "KeyType": "HASH"},
                    {"AttributeName": "SK", "KeyType": "RANGE"},
                ],
                AttributeDefinitions=[
                    {"AttributeName": attr, "AttributeType": "S"}
                    for attr in (
                        "PK",
                        "SK",
                        *(f"GSI{i}{part}" for i in range(1, gsis + 1) for part in ("PK", "SK")),
                    )
                ],
                GlobalSecondaryIndexes=[
                    {
                        "IndexName": f"GSI{i}",
                        "KeySchema": [
                            {"AttributeName": f"GSI{i}PK", "KeyType": "HASH"},
                            {"AttributeName": f"GSI{i}SK", "KeyType": "RANGE"},
                        ],
                        "Projection": {"ProjectionType": "ALL"},
                    }
                    for i in range(1, gsis + 1)
                ],
                BillingMode="PAY_PER_REQUEST",
            )
        db.Table(PROJECTS).put_item(
            Item={"PK": "PROJECT#p1", "SK": "META", "name": "Customer Portal v2", "key": "CP2"}
        )
        yield ProjectsRepository(db, PROJECTS, ACTIVITIES)


def activities(repo: ProjectsRepository) -> list[dict[str, Any]]:
    table = repo._db.Table(ACTIVITIES)
    return table.query(
        KeyConditionExpression="PK = :pk",
        ExpressionAttributeValues={":pk": "PROJECT#p1"},
    )["Items"]


def test_add_member_writes_membership_and_activity(repo: ProjectsRepository) -> None:
    repo.add_member(
        project_id="p1",
        user_id="u-dev",
        email="dev@example.com",
        name="Dev",
        project_role=Role.DEVELOPER,
        invited_by_id="u-pm",
        invited_by_role=Role.PM,
        request_id="req-1",
    )
    member = repo.get_member("p1", "u-dev")
    assert member is not None
    assert member["projectRole"] == "DEVELOPER"
    acts = activities(repo)
    assert len(acts) == 1
    assert acts[0]["type"] == "member.invited"
    assert acts[0]["actor"]["id"] == "u-pm"
    assert acts[0]["requestId"] == "req-1"


def test_add_member_twice_is_409_and_writes_no_second_activity(
    repo: ProjectsRepository,
) -> None:
    kwargs: dict[str, Any] = {
        "project_id": "p1",
        "user_id": "u-dev",
        "email": "dev@example.com",
        "name": "Dev",
        "project_role": Role.DEVELOPER,
        "invited_by_id": "u-pm",
        "invited_by_role": Role.PM,
        "request_id": None,
    }
    repo.add_member(**kwargs)
    with pytest.raises(ProblemError) as excinfo:
        repo.add_member(**kwargs)
    assert excinfo.value.status == 409
    assert len(activities(repo)) == 1


def test_list_projects_for_user(repo: ProjectsRepository) -> None:
    assert repo.list_projects_for_user("u-dev") == []
    repo.add_member(
        project_id="p1",
        user_id="u-dev",
        email="dev@example.com",
        name="Dev",
        project_role=Role.DEVELOPER,
        invited_by_id="u-pm",
        invited_by_role=Role.PM,
        request_id=None,
    )
    assert repo.list_projects_for_user("u-dev") == [
        {"projectId": "p1", "name": "Customer Portal v2", "key": "CP2", "projectRole": "DEVELOPER"}
    ]


def test_remove_member_deletes_and_logs(repo: ProjectsRepository) -> None:
    repo.add_member(
        project_id="p1",
        user_id="u-dev",
        email="dev@example.com",
        name="Dev",
        project_role=Role.DEVELOPER,
        invited_by_id="u-pm",
        invited_by_role=Role.PM,
        request_id=None,
    )
    repo.remove_member(
        project_id="p1",
        user_id="u-dev",
        removed_by_id="u-pm",
        removed_by_role=Role.PM,
        request_id=None,
    )
    assert repo.get_member("p1", "u-dev") is None
    types = sorted(a["type"] for a in activities(repo))
    assert types == ["member.invited", "member.removed"]


def test_remove_unknown_member_is_404(repo: ProjectsRepository) -> None:
    with pytest.raises(ProblemError) as excinfo:
        repo.remove_member(
            project_id="p1",
            user_id="ghost",
            removed_by_id="u-pm",
            removed_by_role=Role.PM,
            request_id=None,
        )
    assert excinfo.value.status == 404
