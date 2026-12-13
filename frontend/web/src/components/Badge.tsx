import type { ReactNode } from "react";
import { humanize } from "../lib/format";

type Tone = "green" | "amber" | "red" | "blue" | "slate" | "violet";

const TONE: Record<Tone, string> = {
  green: "bg-green-100 text-green-800",
  amber: "bg-amber-100 text-amber-800",
  red: "bg-red-100 text-red-800",
  blue: "bg-blue-100 text-blue-800",
  slate: "bg-slate-100 text-slate-700",
  violet: "bg-violet-100 text-violet-800",
};

export function Badge({ tone = "slate", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={`inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${TONE[tone]}`}
    >
      {children}
    </span>
  );
}

const RAG_TONE: Record<string, Tone> = { RED: "red", AMBER: "amber", GREEN: "green" };

export function RagBadge({ rag }: { rag?: string | null }) {
  if (!rag) return null;
  return <Badge tone={RAG_TONE[rag] ?? "slate"}>{rag}</Badge>;
}

const REQ_TONE: Record<string, Tone> = {
  DRAFT: "slate",
  SUBMITTED: "blue",
  IN_REVIEW: "violet",
  PENDING_VALIDATION: "amber",
  APPROVED: "green",
  IN_DEVELOPMENT: "blue",
  SHIPPED: "green",
  REJECTED: "red",
  WITHDRAWN: "slate",
};

export function ReqStatusChip({ status }: { status?: string | null }) {
  if (!status) return null;
  return <Badge tone={REQ_TONE[status] ?? "slate"}>{humanize(status)}</Badge>;
}

const TASK_TONE: Record<string, Tone> = {
  BACKLOG: "slate",
  TODO: "slate",
  IN_PROGRESS: "blue",
  IN_REVIEW: "violet",
  BLOCKED: "red",
  DONE: "green",
  CANCELLED: "slate",
};

export function TaskStatusChip({ status }: { status?: string | null }) {
  if (!status) return null;
  return <Badge tone={TASK_TONE[status] ?? "slate"}>{humanize(status)}</Badge>;
}

const FLAG_TONE: Record<string, Tone> = {
  OVERDUE: "red",
  BLOCKED_TOO_LONG: "red",
  AT_RISK: "amber",
  STALE: "amber",
  PR_WAITING: "amber",
  SLIPPED: "amber",
};

export function FlagBadge({ flag }: { flag: string }) {
  return <Badge tone={FLAG_TONE[flag] ?? "slate"}>{humanize(flag)}</Badge>;
}
