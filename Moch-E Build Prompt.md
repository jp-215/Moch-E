# Moch-E: build brief for v1

## 0. Your role and how to work

You are the lead engineer for **Moch-E**, a project-management platform-as-a-service that does the job of a project manager. Build v1 from this brief.

- Work through the phases in section 14 in order. A phase is finished when its tests pass, it is deployed to the `dev` environment, and you have written a short summary: what was built, how to demo it, and what is left. Stop for review before starting the next phase.
- This brief is the source of truth. An architecture diagram (`Moch-E AWS Architecture.drawio`) may come with it. Where the two differ, follow this brief. In particular, the diagram still shows end-user telemetry and an AdoptionMetrics table, both out of scope for now, and does not show the Sources table added here.
- When something is unclear, choose the simplest option that fits this brief, record it as an ADR in `docs/adr/`, and keep going. Stop and ask before doing anything hard to undo: deleting or replacing AWS resources that hold data, changing DynamoDB key schemas once data exists, or touching `prod`.
- Never commit secrets. Never give the browser direct access to AWS data services.
- **Visibility and governance are the top priorities, for the development side and the business side.** Visibility means everyone can see the true status without having to ask. Governance means clear rules about who may do what, with a complete audit trail. Prefer these two over everything else when trading off.

## 1. The product

A project manager keeps three groups aligned: the development team, the business stakeholders, and the end users. Moch-E mimics that project manager (PM). v1 covers the development team and the business. End users come later.

**For the development team, the PM:**
- Provides the right requirements and data: which epic, key features and subtasks need to be developed.
- Gets general updates from the development team.
- Monitors everything the team does (development work, constraints, delays, whether deadlines are met), plus delays and current status through the software development lifecycle.
- Relies on these sources of truth: meetings, chat rooms, version control (GitHub), the kanban board, and anything written.

**For the business, the PM:**
- Takes in new requirements from the business. The business sets the tone for what gets developed.
- Drafts the business's input into written requirements and communicates them to the development team.
- Tells the business the current status of development: which features within each epic are still to be shipped, and which are already supported.
- Relies on these sources of truth: meetings, written requirements and documentation (emails, notes, the board), and verbal validation.

**For end users (deferred, do not build in v1):** the PM tracks how many users sign on, whether people find value in the app, which features they like most, and how the user base is growing, then reports those adoption metrics to the business, using the adoption dashboard as the source of truth. Build no telemetry ingestion, no AdoptionMetrics table and no adoption views. Keep the design open so they can be added later.

**AI:** Moch-E combines AI with classic system design. Users talk to it through a chatbot-style interface. The AI layer, called the **agentic mesh**, is built outside AWS and is only a placeholder in v1 (section 11). All v1 business logic is deterministic code.

## 2. Scope

In scope for v1:
1. Sign-in with Amazon Cognito and three roles (PM, Developer, Business), with role-based UI and permissions enforced on the server.
2. Projects, members and epics.
3. A requirements lifecycle with business sign-off (including recorded verbal validation), versioning and change requests.
4. Development tracking: epic → feature → subtask, a kanban board, progress updates, blockers, and deadlines whose changes need a reason.
5. Visibility: delay and risk detection, PM health and governance views, a business status view, and status reports that the business acknowledges.
6. Sources of truth captured as evidence (meeting notes, emails, chat excerpts, board snapshots, verbal validations) and linked to requirements and tasks.
7. GitHub integration: webhooks become activities, PRs link to tasks, and task statuses move automatically.
8. A full audit trail (the Activities table).
9. A chat UI shell wired to a stub mesh client.
10. AWS infrastructure as code, CI/CD and observability.

Out of scope for v1:
- The adoption dashboard and every end-user metric.
- The agentic mesh's internals, and any LLM calls inside AWS (no Bedrock).
- Automatic ingestion of meetings and chat rooms. v1 captures them by hand as sources.
- Outbound notifications such as email or Slack. v1 has in-app pending actions only.
- Importing external boards such as Jira or GitHub Projects.
- Mobile apps.

## 3. Architecture

```
Users (PM / Developer / Business)
  │ HTTPS
  ▼
React + TypeScript SPA (Docker container, Nginx) hosted on Railway, outside AWS
  ├─ AWS Amplify Auth ──────────► Amazon Cognito (user pool + groups)
  ├─ Moch-E TypeScript SDK ─────► api.<domain>
  └─ Chat UI ── MeshClient ─────► Agentic mesh (outside AWS, placeholder)

api.<domain>: Route 53 → CloudFront (+ AWS WAF) → API Gateway (REST, Cognito authorizer)
  ├─ /me, /projects/*, /pm/*, /business/*  → PM Lambda (pm-api)
  └─ /dev/*                                → Developer Lambda (dev-api)

GitHub webhooks → API Gateway /ingest/github → SQS (+ DLQ) → Event Processor Lambda
EventBridge Scheduler (daily) ───────────────► SQS → Event Processor Lambda

All Lambdas → DynamoDB: Projects, Requirements, DevTasks, Activities, StatusReports, Sources
Supporting services: IAM, Secrets Manager, KMS, ECR, CloudFormation (via CDK), CloudWatch, X-Ray, CloudTrail
```

Rules:
- The frontend is hosted outside AWS, on Railway. It reaches AWS only through SDKs: AWS Amplify (Auth category) for Cognito, and the Moch-E TypeScript SDK (section 9.3) for the API. The browser never calls DynamoDB, SQS or any other data service directly, and it holds no AWS credentials. Every write goes through a Lambda, where the governance rules and the audit trail are enforced.
- There is one Lambda for PMs and one for developers, as decided. Until a separate Business Lambda is split out (an open item), the PM Lambda also serves shared routes and business routes.
- The Event Processor Lambda is an addition. It handles GitHub events and scheduled digests so the API Lambdas only deal with requests and responses.

## 4. Roles and permissions

The Cognito groups are `PM`, `DEVELOPER` and `BUSINESS`. A user can be in more than one group, and the UI then shows a role switcher. Moch-E stores project membership with a role per project, and users see only the projects they belong to. Every API call is checked twice:
1. The API Gateway authorizer validates the token.
2. The Lambda checks the user's group, their project membership, and the rule for that action.

Hiding buttons in the UI is for convenience. It is not the security boundary.

| Action | PM | Developer | Business |
|---|---|---|---|
| Create a project; invite or remove members | ✓ | — | — |
| Create or edit epics | ✓ | — | — |
| Draft and submit a requirement | ✓ (must cite a source) | — | ✓ |
| Edit a requirement | ✓ while it is in review | — | own drafts only |
| Propose a requirement's priority | ✓ | — | ✓ |
| Change a requirement's priority after submission | ✓ (reason required) | — | — |
| Approve (validate) a requirement | can only record a verbal validation | — | ✓ |
| Request a change to an approved requirement | ✓ | — | ✓ |
| Mark a requirement shipped | ✓ | — | — |
| Create features, bugs and chores | ✓ | — | — |
| Create subtasks | ✓ | only under features assigned to them | — |
| Assign tasks; set priority and estimate | ✓ | — | — |
| Set or change due dates (reason required) | ✓ | — | — |
| Move a task's status | any task (overrides need a reason) | own tasks, by the rules in 5.3 | — |
| Post progress updates | ✓ | own tasks | — |
| Raise blockers | ✓ | own tasks | — |
| Resolve blockers | ✓ | blockers they raised | — |
| Link PRs and branches | ✓ | own tasks | — |
| Capture a source | ✓ | ✓ | ✓ |
| See the kanban board | ✓ | ✓ | — |
| See project health and the governance queue | ✓ | — | — |
| See the business status view | ✓ | ✓ | ✓ |
| Draft, edit and publish status reports | ✓ | — | — |
| Acknowledge status reports | — | — | ✓ |
| See the audit log | everything | own tasks only | own requirements only |

Write tests for every row of this table, covering both the allowed and the refused case.

## 5. Governance rules (top priority)

### 5.1 Audit trail
- Every state change writes an Activity in the same DynamoDB transaction as the change itself (`TransactWriteItems`). If the activity write fails, the change fails too.
- Activities can only be added, never changed. Lambda IAM roles get `PutItem` (with a not-exists condition) and read access on the Activities table, plus an explicit Deny on `UpdateItem` and `DeleteItem`.
- Each activity records:
  - Who: user id, role, and actor type (`USER`, `SYSTEM`, `GITHUB` or `MESH`).
  - What: activity type and entity.
  - When: a UTC timestamp.
  - The before and after values of the fields that changed.
  - A reason, wherever this brief requires one.
  - Linked sources.
  - The request id.
- Use optimistic locking. Every item that can change carries a `version` number, and updates are conditional on the version the client read. A mismatch returns `409 Conflict`.
- CloudTrail records AWS-level actions.

### 5.2 Requirement lifecycle
The main path is `DRAFT → SUBMITTED → IN_REVIEW → PENDING_VALIDATION → APPROVED → IN_DEVELOPMENT → SHIPPED`. A requirement can also end as `REJECTED` or `WITHDRAWN`, and approved requirements can receive change requests.

| Transition | Who | Rule |
|---|---|---|
| DRAFT → SUBMITTED | Business, or the PM on the business's behalf | Needs a title, a description and at least one source. The business may propose a priority. |
| SUBMITTED → IN_REVIEW | PM | — |
| IN_REVIEW → PENDING_VALIDATION | PM | Needs at least one acceptance criterion, a priority (MUST, SHOULD, COULD or WON'T) and an epic. If the PM changes the business's proposed priority, a reason is required. |
| PENDING_VALIDATION → APPROVED | Business (in-app approval), or the PM recording a verbal validation | Creates an immutable version snapshot (v1, v2 and so on). |
| PENDING_VALIDATION → IN_REVIEW | Business, requesting changes | A note is required. |
| SUBMITTED or IN_REVIEW → REJECTED | PM | A reason is required. The business can resubmit as a new draft. |
| DRAFT or SUBMITTED → WITHDRAWN | The business author | — |
| APPROVED → IN_DEVELOPMENT | System | Happens when the first linked task moves to IN_PROGRESS. |
| IN_DEVELOPMENT → SHIPPED | PM | The system suggests it once every linked task is DONE. |

**Verbal validation.** This is one of the business's sources of truth.
- The PM records who validated, when, where (a meeting or a call) and a note, and can link it to a source.
- The requirement becomes APPROVED with `validationMethod = VERBAL`.
- The named business user gets a pending action to confirm it in the app.
- If it is not confirmed within 3 business days, it appears in the PM's governance queue as an "unconfirmed verbal approval". It does not block development.

**Change requests.**
- After a requirement is APPROVED, a change never edits the approved version.
- The business or the PM files a change request with a description and a reason. This creates a new draft version, which goes through IN_REVIEW → PENDING_VALIDATION → APPROVED.
- The previously approved version stays the baseline until the new version is approved.
- While that happens, linked tasks show "scope change pending" so developers can see it.

### 5.3 Task rules
Task statuses are BACKLOG, TODO, IN_PROGRESS, IN_REVIEW, BLOCKED, DONE and CANCELLED. Task types are FEATURE, SUBTASK, BUG and CHORE.

- **BACKLOG → TODO:** PM.
- **TODO → IN_PROGRESS:** the assignee.
  - A feature or subtask must trace to a requirement that has an approved version (status APPROVED, IN_DEVELOPMENT or SHIPPED), either directly or through its parent feature.
  - If it doesn't, the move is refused with `409` and the reason, unless the PM overrides it with a reason.
  - Bugs and chores are exempt.
- **IN_PROGRESS → IN_REVIEW:** the assignee. Warn if no PR is linked.
- **Any open status → BLOCKED:** the assignee or the PM, and only by raising a blocker. A blocker records a description, a severity, and who it is needed from (PM, BUSINESS, EXTERNAL or DEV). Resolving the last open blocker returns the task to its previous status.
- **IN_REVIEW → DONE:** this happens automatically once every linked PR is merged. The assignee can also make the move once every linked PR is merged. Otherwise it takes a PM override with a reason.
- **Cancel, or reopen (DONE → IN_PROGRESS):** PM only, with a reason.
- **Due dates:**
  - Only the PM sets or changes them, and every change needs a reason.
  - Every change is kept in `dueDateHistory`.
  - Slippage (the total days a due date has moved later) is computed and shown.
- **Overrides:** the PM can override any transition. An override needs a reason, is logged as `override.applied`, and is listed in the governance queue.

### 5.4 Status reports
- The system drafts a report, the PM reviews, edits and publishes it, and the business acknowledges it. The business never sees an unpublished draft.
- Published reports can't be edited. A correction is a new report that references the earlier one.
- In v1, drafts come from deterministic templates. The mesh may write the narrative later.

### 5.5 Sources of truth as evidence
- A Source is a captured piece of evidence. The types are:

  | Type | Fields |
  |---|---|
  | MEETING_NOTES | date, attendees, notes, decisions, action items |
  | EMAIL | from, to, date, subject, body excerpt |
  | CHAT_EXCERPT | channel, participants, excerpt |
  | BOARD_SNAPSHOT | board name, date, pasted snapshot |
  | DOCUMENT_NOTE | title, author, excerpt |
  | VERBAL_VALIDATION | who, when, where, what was agreed |

  GitHub events become activities automatically and are not captured as sources.
- Sources can't be edited once captured. A correction is a new source that supersedes the old one.
- Sources can be linked to requirements, tasks and blockers. Every requirement must cite at least one source.
- In v1, capture is manual: users paste text, up to 50 KB. Automatic ingestion from meetings and chat rooms will come later, through the mesh or through integrations.

### 5.6 Security and data protection
- **Cognito:**
  - Invite-only (self-sign-up off). PMs invite members to a project. Users sign in with email.
  - Strong password policy.
  - TOTP MFA, required in prod and optional in dev.
  - Access and ID tokens last 60 minutes; refresh tokens last 30 days.
- **IAM:** one role per Lambda, least privilege, scoped to the specific tables and indexes each one needs.
- **Encryption:** a KMS customer-managed key for DynamoDB, SQS, Secrets Manager and CloudWatch Logs. TLS everywhere.
- **Secrets:** the GitHub webhook secret and the GitHub token or App key live in Secrets Manager. They never appear in code or in frontend config.
- **DynamoDB:** point-in-time recovery on; deletion protection on in staging and prod; CDK `RemovalPolicy.RETAIN`.
- **API:**
  - CORS allows only the Railway frontend domains, plus localhost in dev.
  - API Gateway throttling is on.
  - AWS WAF uses the managed rule groups (core rule set, known bad inputs, IP reputation) plus a rate-based rule.
- **AI governance, for when the mesh connects:** anything the mesh creates is tagged with the `MESH` actor type and lands as a draft or proposal, which a person with the right role must approve. The mesh can never approve requirements, publish reports or change due dates.

## 6. Visibility features (top priority)

### 6.1 Development side
- **Hierarchy:** Epic → Feature → Subtask, with rollups at each level: counts by status, % done, next due date and health.
- **Kanban board** per project, with columns for the task statuses. It can be filtered by epic, assignee and type.
- **My tasks** for developers. Each task shows its approved requirement and acceptance criteria.
- **Task timeline:** status changes, updates, blockers, due-date changes, GitHub commits, PRs and reviews, and linked sources.
- **Delay and risk flags.** Thresholds are configurable per project; these are the defaults:

  | Flag | Condition |
  |---|---|
  | OVERDUE | Past due and not DONE or CANCELLED |
  | AT_RISK | Due within 3 days and not yet IN_REVIEW or DONE |
  | STALE | IN_PROGRESS with no activity for 3 days |
  | BLOCKED_TOO_LONG | A blocker has been open for more than 2 days |
  | SLIPPED | The due date has moved later at least once (show the total days) |
  | PR_WAITING | A linked PR has been open for more than 2 days without a review |

- **Epic health (RAG):**
  - RED if any task is OVERDUE or BLOCKED_TOO_LONG.
  - AMBER if any task is AT_RISK, BLOCKED, STALE or PR_WAITING, or a due date has SLIPPED in the last 14 days.
  - GREEN otherwise.

### 6.2 Business side
- **Epic status view**, in plain language. For each epic it groups the requirements:
  - **Shipped:** the features currently supported within the epic (requirements marked SHIPPED).
  - **In progress:** requirements in development. Each shows its target date, its health, and any blocker on its tasks: the reason in one sentence, and what is needed from whom.
  - **Yet to be shipped:** approved requirements with no work started, plus requirements still in review or waiting for validation, each with its status.
  - **Recent deadline changes** (last 14 days), with their reasons.
- **Requirement tracker:** every requirement the business submitted, from submission to shipped, including who it is currently waiting on.
- **Pending actions:** validations to give, verbal approvals to confirm and reports to acknowledge.
- **Reports feed**, with acknowledgement.
- Business views never show commit-level detail.

### 6.3 PM
- **Portfolio:** projects with RAG and counts. A PM can drill down from portfolio to project to person (a person's open tasks, flags and recent updates).
- **Requirements inbox:** SUBMITTED and IN_REVIEW requirements, oldest first.
- **Health:** every flag from 6.1 in one list, sorted by severity.
- **Governance queue:**
  - pending validations and unconfirmed verbal approvals
  - open change requests
  - deadline changes and overrides in the last 14 days
  - tasks in progress on unapproved scope
  - unacknowledged reports
- **Traceability:** each requirement (with its versions) → its features and subtasks → their PRs → status.
- **Audit log:** filter by entity, actor, activity type and date.
- **Report composer:** edit the draft, then publish it.

## 7. AWS resources

Use region `us-east-1`. Create `dev`, `staging` and `prod` environments as separate CDK stacks; separate AWS accounts are recommended. Write the infrastructure as code with AWS CDK v2 in Python, and tag every resource with `project=moch-e` and `env=<env>`.

| Area | Resource | Configuration |
|---|---|---|
| Identity | Cognito user pool | Groups PM, DEVELOPER and BUSINESS. SPA app client with no secret (SRP plus refresh). Invite-only, with MFA as in 5.6. |
| Edge | Route 53 + ACM | `api.<domain>` for the API, plus a DNS record for the frontend domain on Railway |
| Edge | CloudFront | Sits in front of API Gateway. Caching off for the API. Forwards the Authorization header and query strings. |
| Edge | AWS WAF | Attached to CloudFront, with the rules in 5.6 |
| API | API Gateway (REST) | Cognito user pool authorizer on every route except `/ingest/*`. Request validation, access logs, throttling, one stage per environment. |
| Compute | Lambda `pm-api` | `/me`, `/projects/*`, `/pm/*`, `/business/*` |
| Compute | Lambda `dev-api` | `/dev/*` |
| Compute | Lambda `event-processor` | Reads from SQS: GitHub events, daily digests, health scans |
| Compute | All Lambdas | Container images from ECR, Python 3.12, arm64, Powertools for AWS Lambda (Python), X-Ray tracing on |
| Integration | API Gateway `/ingest/github` | No Cognito. Passes the raw body and the `X-Hub-Signature-256` and `X-GitHub-Event` headers to SQS. The Event Processor verifies the HMAC before doing anything else, drops invalid messages and counts them in a metric. If passing these through a mapping template proves impractical, put a thin receiver Lambda in front and record an ADR. |
| Integration | SQS | `ingest` queue with a DLQ (maxReceiveCount 5), KMS-encrypted |
| Integration | EventBridge Scheduler | Daily digest at 08:30 in each project's timezone (default America/Los_Angeles), delivered to SQS |
| Data | DynamoDB | The tables in section 8: on-demand capacity, PITR, KMS, deletion protection in staging and prod |
| Security | IAM, KMS, Secrets Manager | As in 5.6 |
| Deploy | ECR | One repository per Lambda image, scan on push, images tagged with the git SHA |
| Deploy | CloudFormation (via CDK) | Stacks: identity, data, api, edge, observability |
| Observability | CloudWatch | JSON logs (30-day retention in dev, 365 days in prod) and dashboards. Alarms on API 5xx, Lambda errors and throttles, p95 latency, DLQ depth above 0, and invalid webhook signatures. |
| Observability | X-Ray | Tracing on API Gateway and the Lambdas |
| Audit | CloudTrail | A trail of management events into an encrypted S3 bucket (reuse the account's trail if one exists) |

## 8. Data model (DynamoDB)

The product owner asked for three tables: **Requirements**, **DevTasks** and **Activities**. This brief adds three more: **Projects**, **StatusReports** and **Sources**.

Conventions:
- Projects, activities, reports and sources use ULID ids. Timestamps are ISO-8601 in UTC.
- Every item that can change has `version`, `createdAt`, `createdBy`, `updatedAt` and `updatedBy`.
- Tasks and requirements use readable keys as their ids. Each project has a key of 2 to 6 capital letters (for example `CP2`). Tasks are numbered `CP2-12` and requirements `CP2-R3`.
- Counters live on the project's META item and are incremented atomically. Project keys are unique.

**Projects** (added)

| Item | PK | SK | Main attributes |
|---|---|---|---|
| Project | `PROJECT#<projectId>` | `META` | name, key, description, timezone, health thresholds, task and requirement counters |
| Key lock | `PROJECTKEY#<key>` | `META` | projectId (written with a not-exists condition in the same transaction as the project) |
| Member | `PROJECT#<projectId>` | `MEMBER#<userId>` | email, name, projectRole, invitedBy |
| Epic | `PROJECT#<projectId>` | `EPIC#<epicId>` | title, description, status, targetDate, ownerId |

GSI1 is `USER#<userId>` / `PROJECT#<projectId>`, set on member items. It lists a user's projects.

**Requirements** (core)

| Item | PK | SK | Main attributes |
|---|---|---|---|
| Requirement | `PROJECT#<projectId>` | `REQ#<reqKey>` | title, description, acceptanceCriteria[], priority, proposedPriority, status, epicId, authorId, businessOwnerId, sourceIds[], currentVersion, approvedVersion, validationMethod, changePending |
| Version snapshot | `PROJECT#<projectId>` | `REQ#<reqKey>#V#<0001>` | an immutable copy of an approved version |
| Validation | `PROJECT#<projectId>` | `REQ#<reqKey>#VAL#<ts>` | validator, decision, method (IN_APP or VERBAL), note, where, confirmedAt |
| Change request | `PROJECT#<projectId>` | `REQ#<reqKey>#CR#<crId>` | description, reason, requestedBy, status |

The indexes are set on requirement items:
- GSI1 is `PROJECT#<projectId>#STATUS#<status>` / `updatedAt`, for the inbox and the trackers.
- GSI2 is `EPIC#<epicId>` / `REQ#<reqKey>`.

**DevTasks** (core)

| Item | PK | SK | Main attributes |
|---|---|---|---|
| Task | `PROJECT#<projectId>` | `TASK#<taskKey>` | type, title, description, parentKey, epicId, requirementKeys[], assigneeId, status, previousStatus, priority, estimate, dueDate, dueDateHistory[], links (prs[], branches[], issues[]), flags[], scopeChangePending, lastActivityAt |
| Update | `PROJECT#<projectId>` | `TASK#<taskKey>#UPD#<ts>` | authorId, text, percentComplete, nextSteps, risks |
| Blocker | `PROJECT#<projectId>` | `TASK#<taskKey>#BLK#<blockerId>` | description, severity, neededFrom, raisedBy, raisedAt, resolvedBy, resolvedAt, resolution |

The indexes are set on task items:
- GSI1 is `USER#<assigneeId>` / `<status>#<dueDate>`, for "my tasks".
- GSI2 is `EPIC#<epicId>` / `TASK#<taskKey>`, for rollups.
- GSI3 is `PROJECT#<projectId>#STATUS#<status>` / `<dueDate>`, for board columns and risk scans.

**Activities** (core, append-only)

| Item | PK | SK | Main attributes |
|---|---|---|---|
| Activity | `PROJECT#<projectId>` | `ACT#<ts>#<activityId>` | type, actor (id, role, actorType), entity (type, id), summary (one readable sentence), before, after, reason, sourceIds[], requestId |

- GSI1 is `ENTITY#<entityType>#<entityId>` / `<ts>`, for timelines and entity history.
- GSI2 is `ACTOR#<userId>` / `<ts>`, for the person drill-down.
- No TTL.

Activity types:
- **Projects:** `project.created`, `member.invited`, `member.removed`, `epic.created`, `epic.updated`
- **Requirements:** `requirement.drafted`, `requirement.submitted`, `requirement.updated`, `requirement.review_started`, `requirement.sent_for_validation`, `requirement.validated`, `requirement.changes_requested`, `requirement.verbal_validation_recorded`, `requirement.verbal_validation_confirmed`, `requirement.rejected`, `requirement.withdrawn`, `requirement.change_requested`, `requirement.version_created`, `requirement.priority_changed`, `requirement.shipped`
- **Tasks and blockers:** `task.created`, `task.assigned`, `task.status_changed`, `task.due_date_changed`, `task.update_posted`, `task.requirement_links_changed`, `task.cancelled`, `task.reopened`, `blocker.raised`, `blocker.resolved`
- **GitHub:** `github.commit_pushed`, `github.pr_opened`, `github.pr_review_submitted`, `github.pr_merged`, `github.pr_closed`
- **Sources and reports:** `source.captured`, `report.drafted`, `report.published`, `report.acknowledged`
- **Overrides:** `override.applied`

**StatusReports** (added)

| Item | PK | SK | Main attributes |
|---|---|---|---|
| Report | `PROJECT#<projectId>` | `REPORT#<reportId>` | type (DAILY, WEEKLY or ON_DEMAND), periodStart, periodEnd, status (DRAFT or PUBLISHED), content (structured sections: shipped, in progress, yet to ship, blocked, at risk, deadline changes, requirement changes, decisions, asks for the business), generatedBy, publishedBy, publishedAt, supersedes |
| Acknowledgement | `PROJECT#<projectId>` | `REPORT#<reportId>#ACK#<userId>` | acknowledgedAt, comment |

GSI1 is `PROJECT#<projectId>#STATUS#<status>` / `periodStart`.

**Sources** (added)

| Item | PK | SK | Main attributes |
|---|---|---|---|
| Source | `PROJECT#<projectId>` | `SRC#<sourceId>` | type, title, occurredAt, capturedBy, participants[], content (up to 50 KB), decisions[], actionItems[], linkedEntities[], supersedes |

GSI1 is `PROJECT#<projectId>#TYPE#<type>` / `occurredAt`.

## 9. API and SDK

### 9.1 Conventions
- **Contract:** the OpenAPI 3.1 file `openapi/moch-e.yaml` is the source of truth. Lambdas validate requests and responses with Pydantic models that match it, and the SDK is generated from it.
- **Auth:** send the Cognito ID token in the `Authorization` header. Use the format the REST API Cognito authorizer expects (normally the raw token, without a `Bearer` prefix), confirm it in phase 1, and make the SDK match. Lambdas read `sub`, `email` and `cognito:groups` from the authorizer claims.
- **Errors:** RFC 7807 `application/problem+json`.

  | Status | Meaning |
  |---|---|
  | 400 | Validation error |
  | 401 | Not authenticated |
  | 403 | Wrong role, not a project member, or a rule refused the action |
  | 404 | Not found |
  | 409 | Version conflict, or a transition that isn't allowed (list the allowed transitions in the response) |

- **Writes and lists:** writes take `expectedVersion`. Lists use cursor pagination (`?cursor=&limit=`). A write that requires a reason rejects an empty one.

### 9.2 Routes

**pm-api: shared routes (any project member)**

| Route | Purpose |
|---|---|
| `GET /me` | Profile, groups and projects |
| `GET /projects` | My projects |
| `GET /projects/{projectId}` | Overview: epics with rollups and RAG |
| `GET /projects/{projectId}/status` | Business epic status view (6.2) |
| `GET /projects/{projectId}/activities` | Audit log and timelines, filtered by role as in section 4 |
| `GET /projects/{projectId}/pending-actions` | My pending actions |
| `POST /projects/{projectId}/sources`, `GET /projects/{projectId}/sources`, `GET /projects/{projectId}/sources/{sourceId}` | Capture and read sources |

**pm-api: PM routes (PM group)**

| Route | Purpose |
|---|---|
| `POST /pm/projects`, `PATCH /pm/projects/{projectId}` | Create or update a project |
| `POST /pm/projects/{projectId}/members`, `DELETE /pm/projects/{projectId}/members/{userId}` | Invite a member (creates the Cognito user if needed, adds them to the group and stores the membership), or remove one |
| `POST /pm/projects/{projectId}/epics`, `PATCH /pm/projects/{projectId}/epics/{epicId}` | Epics |
| `GET /pm/projects/{projectId}/requirements?status=` | Requirements inbox |
| `POST /pm/projects/{projectId}/requirements` | Draft a requirement on the business's behalf (a source is required) |
| `PATCH /pm/projects/{projectId}/requirements/{reqKey}` | Refine a requirement while it is IN_REVIEW |
| `POST /pm/projects/{projectId}/requirements/{reqKey}/transition` | `start_review`, `send_for_validation`, `reject` or `mark_shipped` |
| `POST /pm/projects/{projectId}/requirements/{reqKey}/verbal-validation` | Record a verbal validation |
| `POST /pm/projects/{projectId}/requirements/{reqKey}/change-requests` | Change request started by the PM |
| `POST /pm/projects/{projectId}/tasks`, `PATCH /pm/projects/{projectId}/tasks/{taskKey}` | Create, assign and prioritize tasks |
| `POST /pm/projects/{projectId}/tasks/{taskKey}/due-date` | Change a due date (reason required) |
| `POST /pm/projects/{projectId}/tasks/{taskKey}/override` | Override a status (reason required) |
| `GET /pm/portfolio`, `GET /pm/projects/{projectId}/people/{userId}` | Portfolio and person drill-down |
| `GET /pm/projects/{projectId}/health` | Flags and RAG |
| `GET /pm/projects/{projectId}/governance` | Governance queue |
| `GET /pm/projects/{projectId}/traceability` | Requirement → tasks → PRs |
| `POST /pm/projects/{projectId}/reports`, `PATCH /pm/projects/{projectId}/reports/{reportId}`, `POST /pm/projects/{projectId}/reports/{reportId}/publish` | Draft on demand, edit and publish reports |

**pm-api: business routes (BUSINESS group)**

| Route | Purpose |
|---|---|
| `POST /business/projects/{projectId}/requirements` | Create a draft, optionally submitting it straight away |
| `PATCH /business/projects/{projectId}/requirements/{reqKey}` | Edit an own draft |
| `POST /business/projects/{projectId}/requirements/{reqKey}/submit` and `/withdraw` | Submit or withdraw |
| `POST /business/projects/{projectId}/requirements/{reqKey}/validation` | Approve, or request changes |
| `POST /business/projects/{projectId}/requirements/{reqKey}/confirm-verbal` | Confirm a recorded verbal validation |
| `POST /business/projects/{projectId}/requirements/{reqKey}/change-requests` | Request a change |
| `GET /business/projects/{projectId}/requirements` | Requirement tracker |
| `GET /business/projects/{projectId}/reports`, `POST /business/projects/{projectId}/reports/{reportId}/acknowledge` | Published reports and acknowledgement |

**dev-api (DEVELOPER and PM groups).** Developers act on their own tasks; PMs may act on any task.

| Route | Purpose |
|---|---|
| `GET /dev/tasks?projectId=&status=` | My tasks |
| `GET /dev/projects/{projectId}/board` | Kanban board |
| `GET /dev/projects/{projectId}/tasks/{taskKey}` | Task detail: approved requirement and acceptance criteria, scope-change flag, blockers, updates, timeline |
| `POST /dev/projects/{projectId}/tasks` | Create a subtask under a feature assigned to me |
| `POST /dev/projects/{projectId}/tasks/{taskKey}/transition` | Move a status by the rules in 5.3 |
| `POST /dev/projects/{projectId}/tasks/{taskKey}/updates` | Post a progress update |
| `POST /dev/projects/{projectId}/tasks/{taskKey}/blockers` | Raise a blocker |
| `POST /dev/projects/{projectId}/tasks/{taskKey}/blockers/{blockerId}/resolve` | Resolve a blocker |
| `POST /dev/projects/{projectId}/tasks/{taskKey}/links` | Link a PR, branch or issue |

**event-processor** has no HTTP routes of its own.
- **GitHub events:** parse task keys (for example `CP2-12`) from branch names, PR titles and commit messages, and write `github.*` activities. Update `lastActivityAt`. Move tasks automatically: IN_PROGRESS → IN_REVIEW when a PR opens, and IN_REVIEW → DONE when every linked PR is merged. Record these moves with actor type `GITHUB`.
- **Daily digest:** run the health scan, then draft a StatusReport for the PM to review.

### 9.3 SDK
- `packages/sdk` is a TypeScript client generated from the OpenAPI spec (types from `openapi-typescript`, client from `openapi-fetch`).
- `createMochEClient({ baseUrl, getIdToken })` attaches the token to every call and turns problem+json responses into typed errors.
- The frontend reaches AWS only through Amplify Auth and this SDK. Keep the SDK framework-agnostic so the agentic mesh can use it later. A Python SDK generated from the same spec can follow when the mesh needs one.

## 10. Frontend

**Stack:** React with TypeScript (strict), Vite, React Router, TanStack Query, Tailwind CSS with shadcn/ui, and Zod for forms. These are defaults; record any change as an ADR.

**Auth:**
- Use Amplify Auth against the Cognito user pool: sign-in, MFA setup, forgotten password, and the password change on first login for invited users.
- After sign-in, read `cognito:groups` from the ID token. PMs land on Portfolio, developers on My tasks, and business users on Epic status. Users in several groups get a role switcher.

**Runtime config:** at startup the container writes `/config.js` from environment variables: the API base URL, the Cognito region, user pool id and client id, and the mesh's enabled flag and URL. That way one image serves every environment.

**Hosting:** a multi-stage Dockerfile (a Node build, then Nginx serving the static files) with SPA fallback, gzip and security headers. Include a CSP that allows only the API, Cognito and mesh origins. Deploy it to Railway.

**Views**

| Role | Views |
|---|---|
| PM | Portfolio; project overview (epics with rollups and RAG); requirements inbox and editor (acceptance criteria, priority, epic, sources, send for validation, record verbal validation); breakdown (create features and subtasks from an approved requirement); board; health; governance queue; traceability; audit log; report composer; members |
| Developer | My tasks; task detail (approved requirement, acceptance criteria, scope-change banner, timeline, updates, blockers, PR links); board; raise blocker; post update |
| Business | Epic status; submit requirement (with source capture: meeting notes, email, note, verbal); requirement tracker; pending actions (validate, confirm verbal approvals, acknowledge reports); reports |
| Everyone | Chat panel (section 11), capture source, profile |

## 11. Agentic mesh (placeholder)

The mesh is built outside AWS and its design is still to come. Build no agent logic, prompts or LLM calls. Build only the connection point, so the mesh can plug in later.

**Chat UI.** A chatbot-style panel opens as a drawer on every page. It has a message list, an input box and streamed replies, and it talks to a `MeshClient` interface:
  ```ts
  interface MeshClient {
    send(input: {
      conversationId: string;
      text: string;
      context: { role: "PM" | "DEVELOPER" | "BUSINESS"; projectId?: string; route: string };
    }): AsyncIterable<MeshEvent>;
  }
  type MeshEvent =
    | { type: "token"; text: string }
    | { type: "message"; text: string }
    | { type: "error"; message: string }
    | { type: "done" };
  ```
  Ship a `StubMeshClient` that replies "The agentic mesh isn't connected yet." The `meshEnabled` and `meshUrl` settings in the runtime config will switch to the real client later.

**Mesh access to Moch-E.** Prepare this but don't build it yet. Plan a Cognito app client that uses the client-credentials grant with custom scopes (`moch-e/read`, `moch-e/propose`), plus the `MESH` actor type in activities. Write the ADR, but don't build mesh routes yet.

**Governance.** The rules in 5.6 apply: anything the mesh produces is a draft or proposal that a person approves.

## 12. Repository and conventions

```
/web                  React + TypeScript app, Dockerfile, nginx.conf
/packages/sdk         generated TypeScript SDK
/openapi/moch-e.yaml  API contract
/services
  /common             Pydantic models, auth, repositories, activity writer, rules (state machines, permissions, health)
  /pm_api             pm-api Lambda (Dockerfile)
  /dev_api            dev-api Lambda (Dockerfile)
  /event_processor    event-processor Lambda (Dockerfile)
/infra                AWS CDK v2 app (Python)
/scripts              seed data and local helpers
/docs/adr             decision records
```

- **Python:** 3.12, managed with uv. Use ruff, mypy (strict), pytest with moto for DynamoDB, and Powertools for AWS Lambda (Logger, Tracer, Metrics, event handler).
- **TypeScript:** pnpm workspaces, strict mode, ESLint, Prettier and Vitest, plus a Playwright smoke test for each role.
- **Rules as pure code:** the business rules (requirement and task state machines, the permission matrix, health flags) live in pure Python modules in `services/common`. Every allowed and refused transition has a unit test.

## 13. CI/CD and environments

- GitHub Actions authenticates to AWS with OIDC. No long-lived keys.
- **On every pull request:** lint, typecheck and unit tests (Python and TypeScript), `cdk synth`, a build of the images without pushing, and a check that the SDK matches the current spec.
- **On merge to `main`:**
  1. Push the Lambda images to ECR, tagged with the git SHA.
  2. Run `cdk deploy` to `dev`.
  3. Deploy the frontend container to the Railway `dev` service.
  4. Run the Playwright smoke tests.
- **Staging and prod:** release on a version tag, gated by a GitHub Environment approval.
- **Railway:** one service per environment, built from `web/Dockerfile`. Environment variables supply the runtime config.

## 14. Build phases

Each phase ends deployed to `dev` with its tests passing. The step numbers refer to the demo script in section 15.

| Phase | What to build | Done when |
|---|---|---|
| 0. Foundations | Repository layout, tooling, CI, CDK bootstrap, empty stacks per environment, ADR template | Pull-request checks pass and `cdk deploy` to `dev` works |
| 1. Identity and access | Cognito pool, groups and client; the invite flow; API Gateway with the authorizer; `pm-api` and `dev-api` skeletons; `GET /me`; the permission module; SDK generation; frontend sign-in, a landing page per role, and the role switcher | The three seed users sign in and land on their role's page. Calling another role's routes returns 403. Every permission-matrix test passes. |
| 2. Governance core | Projects, members and epics; the full requirement lifecycle, including verbal validation, versions and change requests; source capture; activities written in the same transaction; optimistic locking; the audit log view | Steps 1–4 and 11 work, plus the requirement side of step 10. Every allowed and refused requirement transition is tested. IAM denies update and delete on Activities. |
| 3. Development tracking and visibility | DevTasks of every type; breakdown from approved requirements; the board and My tasks; updates and blockers; due-date changes with reasons; the task rules in 5.3; health flags and epic RAG; the PM health view and person drill-down | Steps 5–8 and the scope-change banner from step 10 work. Health flags on seed data match the rules. |
| 4. GitHub | `/ingest/github` → SQS → Event Processor with HMAC verification; activities from commits, PRs and reviews; key-based linking; automatic IN_REVIEW and DONE moves; the PR_WAITING flag | Step 9 works against a test repository. |
| 5. Business visibility and reports | The epic status view, requirement tracker and pending actions; StatusReports from draft to published to acknowledged; the daily digest via EventBridge Scheduler; the governance queue; traceability | Steps 12 and 13 work. |
| 6. Chat shell | The chat drawer, the `MeshClient` interface and the stub, runtime config flags, and the ADR on mesh access | The chat panel works on every page for every role, with the stub. |
| 7. Edge and hardening | CloudFront, WAF and the custom domain; alarms and dashboards; CloudTrail; MFA required in prod; a small load smoke test; README and runbook | The full demo runs through `api.<domain>`, and alarms fire when tested. |

## 15. Seed data and demo script

**Seed data** (dev only, `scripts/seed.py`):
- **Users:** `pm@example.com` (PM), `dev@example.com` (DEVELOPER), `biz@example.com` (BUSINESS).
- **Project:** "Customer Portal v2", key `CP2`, timezone America/Los_Angeles.
- **Epic "Self-service billing":**

  | Requirement | Status | Linked work |
  |---|---|---|
  | `CP2-R1` "Customers can see a list of their invoices" | SHIPPED | `CP2-1`, DONE |
  | `CP2-R2` "Customers can update their payment method" | SHIPPED | `CP2-2`, DONE |
  | `CP2-R3` "Customers can download past invoices as PDF" | created during the demo | — |
  | `CP2-R4` "Customers can request a refund" | PENDING_VALIDATION | — |
  | `CP2-R5` "Customers can download tax receipts" | SUBMITTED | waiting in the PM's inbox |

- **Sources:**
  - Meeting notes from the "Monday business sync". Decision: downloadable invoice PDFs are the top billing priority.
  - An email from the business about refunds.
  - A chat excerpt from #billing-dev about which PDF library to use.

**Demo script.** Every step must show up in the audit log with actor, time and reason.
1. The PM creates "Customer Portal v2" (`CP2`) and invites `dev@` and `biz@`.
2. `biz@` submits "Customers can download past invoices as PDF" (it becomes `CP2-R3`). It cites the Monday business sync meeting notes and proposes priority MUST.
3. The PM starts the review and adds acceptance criteria:
   - "The PDF matches the invoice shown on screen."
   - "Invoices from the last 24 months are available."
   - "The download starts within 3 seconds."

   The PM then links the epic "Self-service billing" and sends the requirement for validation.
4. `biz@` approves it, and `CP2-R3` v1 becomes APPROVED.
5. The PM creates feature `CP2-3` "Invoice PDF download" with subtasks `CP2-4` "PDF template" and `CP2-5` "Download button", all due in 5 days. The PM also creates feature `CP2-6` "Tax receipts", linked to `CP2-R5`, which is still unapproved. All four tasks are assigned to `dev@`.
6. `dev@` moves `CP2-4` to IN_PROGRESS, which is allowed because it traces to the approved `CP2-R3`, and posts the update "Template renders; storing generated PDFs next." When `dev@` tries to start `CP2-6`, the move is refused with 409 and the reason: `CP2-R5` isn't approved.
7. `dev@` raises a blocker on `CP2-5`: "Payment provider sandbox credentials not issued", needed from EXTERNAL. The task becomes BLOCKED and the epic turns AMBER.
8. The PM moves `CP2-3`'s due date 7 days later with the reason "Waiting on payment provider sandbox access."
   - The task shows a slippage of 7 days.
   - The business status view shows the new date and the reason.
9. `dev@` opens a PR titled "CP2-4 invoice PDF template", and `CP2-4` moves to IN_REVIEW. When the PR is merged, `CP2-4` becomes DONE. Both appear on the task timeline as GitHub activities.
10. `biz@` requests a change to `CP2-R3`: "Include the company VAT number on the PDF."
    - Version 2 goes through review, validation and approval.
    - Until v2 is approved, `CP2-3`, `CP2-4` and `CP2-5` show "scope change pending".
11. On a Thursday call, the business lead verbally approves the refunds scope (`CP2-R4`).
    - The PM records the verbal validation (who, when, the call, a note), and `CP2-R4` becomes APPROVED (VERBAL).
    - `biz@` confirms it in the app the next day.
    - A verbal approval left unconfirmed for 3 business days shows up in the governance queue.
12. The next morning's digest drafts a report, which the PM edits and publishes. `biz@` sees the following, then acknowledges the report:
    - **Shipped:** invoice list, payment method update.
    - **In progress:** invoice PDF download. Its due date moved 7 days later, waiting on payment provider sandbox access, and the download button is blocked on the same issue.
    - **Yet to ship:** refunds, tax receipts.
13. The PM opens three views:
    - The governance queue: the change request, verbal approvals, the deadline change and any overrides.
    - Traceability: `CP2-R3` → `CP2-3`, `CP2-4`, `CP2-5` → the PR → their statuses.
    - The audit log, filtered to `CP2-R3`.

## 16. Open items (do not build; leave room for them)
- **The agentic mesh:** its contract, its authentication, and what it reads and proposes. The design will come from the product owner.
- **The adoption dashboard and end-user metrics:** sign-ons, perceived value, favourite features, and adoption reporting to the business. These will need telemetry ingestion and an AdoptionMetrics table, so keep `/ingest` and the Event Processor generic enough to add them.
- **A notification system:** email, Slack and so on. v1 has in-app pending actions only.
- **The portfolio-level rollup hierarchy** (portfolio → project → person), beyond the v1 drill-down.
- **A separate Business Lambda** split out of `pm-api`.
- **Automatic ingestion of meetings and chat rooms,** and importing external boards (Jira, GitHub Projects).

## Appendix: where each use case is covered

| # | Use case from the product owner | Covered in |
|---|---|---|
| 1 | Log in as a PM, developer or business user. Credentials are checked against the Cognito user pool, and the role decides how the frontend looks. | §4, §10, phase 1 |
| 2 | The business provides new requirements from meetings, emails, notes, the board, and verbal conversations. | §5.2, §5.5, business views |
| 3 | The business sets the tone of what gets developed. | Proposed priority and sign-off (§5.2) |
| 4 | The PM drafts requirements from the business and communicates them to the development team. | §5.2 review, breakdown (§6.3) |
| 5 | The PM gives developers the right requirements and data: the epic, key features and subtasks to build. | §6.1, task detail shows the approved requirement |
| 6 | The PM gets general updates from the development team. | Task updates (§6.1) |
| 7 | The PM monitors development activity, constraints, delays, deadlines and status through the lifecycle. | Blockers, health flags, due-date history, GitHub (§5.3, §6.1) |
| 8 | The development team's sources of truth: meetings, chat rooms, GitHub, the kanban board, written material. | Sources (§5.5), GitHub (phase 4), the board |
| 9 | The PM tells the business which features within each epic are still to ship and which are already supported. | Epic status view (§6.2), reports (§5.4) |
| 10 | The business's sources of truth: meetings, written requirements (emails, notes, the board), verbal validation. | §5.5, verbal validation (§5.2) |
| 11 | A chatbot-style interface, with the AI layer outside AWS. | §11 |
| 12 | End-user adoption: sign-ons, perceived value, favourite features, reporting adoption to the business. | Deferred (§16) |
