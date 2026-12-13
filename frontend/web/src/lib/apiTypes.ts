/**
 * Convenience types derived from the generated SDK schema, plus local
 * interfaces for the response parts the OpenAPI spec leaves untyped
 * (they mirror what the Lambdas actually return).
 */
import type { paths } from "@moch-e/sdk";

type Json<T> = T extends { content: { "application/json": infer R } } ? R : never;

export type Me = Json<paths["/me"]["get"]["responses"][200]>;
export type ProjectRef = Me["projects"][number];
export type ProjectOverview = Json<paths["/projects/{projectId}"]["get"]["responses"][200]>;
export type EpicRollup = ProjectOverview["epics"][number];
export type BusinessStatus = Json<paths["/projects/{projectId}/status"]["get"]["responses"][200]>;
export type Activity = Json<
  paths["/projects/{projectId}/activities"]["get"]["responses"][200]
>["activities"][number];
export type PendingAction = Json<
  paths["/projects/{projectId}/pending-actions"]["get"]["responses"][200]
>["actions"][number];
export type SourceRef = Json<
  paths["/projects/{projectId}/sources"]["get"]["responses"][200]
>["sources"][number];
export type CaptureSource =
  paths["/projects/{projectId}/sources"]["post"]["requestBody"]["content"]["application/json"];
export type Requirement = Json<
  paths["/pm/projects/{projectId}/requirements"]["get"]["responses"][200]
>["requirements"][number];
export type TrackerRow = Json<
  paths["/business/projects/{projectId}/requirements"]["get"]["responses"][200]
>["requirements"][number];
export type PortfolioProject = Json<
  paths["/pm/portfolio"]["get"]["responses"][200]
>["projects"][number];
export type Task = Json<paths["/dev/tasks"]["get"]["responses"][200]>["tasks"][number];
export type BoardCard = Json<
  paths["/dev/projects/{projectId}/board"]["get"]["responses"][200]
>["columns"][string][number];
export type TaskDetail = Json<
  paths["/dev/projects/{projectId}/tasks/{taskKey}"]["get"]["responses"][200]
>;
export type Report = Json<
  paths["/pm/projects/{projectId}/reports"]["get"]["responses"][200]
>["reports"][number];
export type ReportContent = NonNullable<Report["content"]>;
export type Health = Json<paths["/pm/projects/{projectId}/health"]["get"]["responses"][200]>;
export type GovernanceQueue = Json<
  paths["/pm/projects/{projectId}/governance"]["get"]["responses"][200]
>;
export type Traceability = Json<
  paths["/pm/projects/{projectId}/traceability"]["get"]["responses"][200]
>;

// ---------------------------------------------------------------- constants

export const TASK_STATUSES = [
  "BACKLOG",
  "TODO",
  "IN_PROGRESS",
  "IN_REVIEW",
  "BLOCKED",
  "DONE",
  "CANCELLED",
] as const;

export const REQUIREMENT_STATUSES = [
  "DRAFT",
  "SUBMITTED",
  "IN_REVIEW",
  "PENDING_VALIDATION",
  "APPROVED",
  "IN_DEVELOPMENT",
  "SHIPPED",
  "REJECTED",
  "WITHDRAWN",
] as const;

export const SOURCE_TYPES = [
  "MEETING_NOTES",
  "EMAIL",
  "CHAT_EXCERPT",
  "BOARD_SNAPSHOT",
  "DOCUMENT_NOTE",
  "VERBAL_VALIDATION",
] as const;
export type SourceType = (typeof SOURCE_TYPES)[number];

export const TASK_TYPES = ["FEATURE", "SUBTASK", "BUG", "CHORE"] as const;
export const PRIORITIES = ["HIGH", "MEDIUM", "LOW"] as const;

// -------------------------------------------- shapes the spec leaves loose

export interface Member {
  userId: string;
  email?: string;
  name?: string;
  projectRole?: string;
}

export interface FlagRow {
  flag: string;
  taskKey: string;
  title?: string;
  status: string;
  assigneeId?: string | null;
  dueDate?: string | null;
  slippageDays?: number;
  epicId?: string | null;
}

export interface LinkedRequirement {
  reqKey: string;
  status: string;
  changePending?: boolean;
  approvedVersion?: number;
  title?: string;
  acceptanceCriteria?: string[];
}

export interface TaskUpdateRow {
  authorId?: string;
  text?: string;
  percentComplete?: number | null;
  nextSteps?: string | null;
  risks?: string | null;
  createdAt?: string;
}

export interface BlockerRow {
  blockerId: string;
  description?: string;
  severity?: string;
  neededFrom?: string;
  raisedBy?: string;
  raisedAt?: string;
  resolvedAt?: string | null;
  resolution?: string | null;
}

export interface TimelineRow {
  type?: string;
  summary?: string;
  at?: string;
}

export interface StatusBlocker {
  taskKey?: string;
  summary?: string;
  neededFrom?: string;
}

export interface StatusEpic {
  epicId: string;
  title?: string;
  shipped: { reqKey: string; title?: string }[];
  inProgress: {
    reqKey: string;
    title?: string;
    targetDate?: string | null;
    health?: string;
    blockers?: StatusBlocker[];
  }[];
  yetToShip: { reqKey: string; title?: string; status: string }[];
}

export interface DeadlineChange {
  taskKey?: string;
  title?: string;
  from?: string;
  to?: string;
  reason?: string;
  changedAt?: string;
}

export interface GovPendingValidation {
  reqKey: string;
  title?: string;
  since?: string;
}

export interface GovVerbalApproval {
  reqKey: string;
  title?: string;
  validator?: string;
  recordedAt?: string;
  businessDaysOld?: number;
  overdue?: boolean;
}

export interface GovChangeRequest {
  reqKey: string;
  crId?: string;
  description?: string;
  reason?: string;
  requestedBy?: string;
}

export interface GovActivityRow {
  summary?: string;
  reason?: string;
  at?: string;
}

export interface GovUnapprovedTask {
  taskKey: string;
  title?: string;
}

export interface GovUnackedReport {
  reportId: string;
  periodStart?: string;
  publishedAt?: string;
  awaiting?: string[];
}

export interface TracePr {
  url?: string;
  title?: string;
  merged?: boolean;
}

export interface TraceTask {
  taskKey: string;
  type?: string;
  title?: string;
  status: string;
  prs?: TracePr[];
}

export interface TraceRequirement {
  reqKey: string;
  title?: string;
  status: string;
  approvedVersion?: number;
  versions?: { versionNumber?: number; approvedAt?: string }[];
  tasks?: TraceTask[];
}
