import { useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { Badge, ReqStatusChip, TaskStatusChip } from "../components/Badge";
import {
  btnDanger,
  btnPrimary,
  btnSecondary,
  Card,
  Empty,
  ErrorNote,
  FormRow,
  inputCls,
  Loading,
} from "../components/Form";
import {
  PRIORITIES,
  type Member,
  type Requirement,
  type TraceRequirement,
  type TraceTask,
} from "../lib/apiTypes";
import { required } from "../lib/errors";
import { fmtDateTime, humanize } from "../lib/format";
import { membersOf, useProjectId, useProjectOverview, useSources } from "../lib/useProject";
import { useRequirement } from "../lib/useRequirement";

export default function RequirementPage() {
  const projectId = useProjectId();
  const { reqKey } = useParams<{ reqKey: string }>();
  if (!reqKey) throw new Error("Missing reqKey in the route.");

  const requirement = useRequirement(projectId, reqKey);
  const overview = useProjectOverview(projectId);

  if (requirement.isLoading) return <Loading />;
  if (requirement.error) return <ErrorNote error={requirement.error} />;
  if (!requirement.data) return <Empty>Requirement {reqKey} was not found.</Empty>;

  const req = requirement.data;
  const members = membersOf(overview.data);
  const epics = overview.data?.epics ?? [];

  return (
    <div className="space-y-6" key={`${req.reqKey}:${req.version ?? 0}`}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">
            <span className="mr-2 font-mono text-sm text-slate-500">{req.reqKey}</span>
            {req.title}
          </h1>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-slate-600">
            <ReqStatusChip status={req.status} />
            {req.changePending && <Badge tone="amber">Change pending</Badge>}
            <span>
              Priority: <strong>{req.priority ?? "—"}</strong>
              {req.proposedPriority && (
                <span className="ml-1 text-xs text-slate-500">
                  (proposed {req.proposedPriority})
                </span>
              )}
            </span>
            {typeof req.approvedVersion === "number" && req.approvedVersion > 0 && (
              <span className="text-xs text-slate-500">approved v{req.approvedVersion}</span>
            )}
          </div>
        </div>
      </div>

      <Editor projectId={projectId} requirement={req} epics={epics} />
      <Actions projectId={projectId} requirement={req} />
      <SourcesList projectId={projectId} requirement={req} />
      {req.status === "PENDING_VALIDATION" && (
        <VerbalValidationForm projectId={projectId} requirement={req} members={members} />
      )}
      <ChangeRequestForm projectId={projectId} reqKey={req.reqKey} />
      <Breakdown projectId={projectId} requirement={req} members={members} />
    </div>
  );
}

function invalidateRequirement(
  queryClient: ReturnType<typeof useQueryClient>,
  projectId: string,
  reqKey: string,
) {
  void queryClient.invalidateQueries({ queryKey: ["requirement", projectId, reqKey] });
  void queryClient.invalidateQueries({ queryKey: ["requirements", projectId] });
  void queryClient.invalidateQueries({ queryKey: ["traceability", projectId] });
}

function Editor({
  projectId,
  requirement,
  epics,
}: {
  projectId: string;
  requirement: Requirement;
  epics: { epicId: string; title: string }[];
}) {
  const queryClient = useQueryClient();
  const editable = requirement.status === "IN_REVIEW";
  const [title, setTitle] = useState(requirement.title);
  const [description, setDescription] = useState(requirement.description ?? "");
  const [acText, setAcText] = useState((requirement.acceptanceCriteria ?? []).join("\n"));
  const [priority, setPriority] = useState(requirement.priority ?? "");
  const [epicId, setEpicId] = useState(requirement.epicId ?? "");

  const save = useMutation({
    mutationFn: async () => {
      const { data } = await api().PATCH("/pm/projects/{projectId}/requirements/{reqKey}", {
        params: { path: { projectId, reqKey: requirement.reqKey } },
        body: {
          expectedVersion: requirement.version ?? 1,
          title,
          description,
          acceptanceCriteria: acText
            .split("\n")
            .map((l) => l.trim())
            .filter(Boolean),
          priority: priority || null,
          epicId: epicId || null,
        },
      });
      return required(data);
    },
    onSuccess: () => invalidateRequirement(queryClient, projectId, requirement.reqKey),
  });

  if (!editable) {
    return (
      <Card title="Details">
        <p className="whitespace-pre-wrap text-sm text-slate-700">
          {requirement.description || "No description."}
        </p>
        <h3 className="mt-4 text-xs font-semibold uppercase text-slate-500">
          Acceptance criteria
        </h3>
        {(requirement.acceptanceCriteria ?? []).length === 0 ? (
          <p className="mt-1 text-sm text-slate-500">None yet.</p>
        ) : (
          <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-700">
            {(requirement.acceptanceCriteria ?? []).map((ac, i) => (
              <li key={i}>{ac}</li>
            ))}
          </ul>
        )}
        <p className="mt-4 text-xs text-slate-500">
          Epic: {epics.find((e) => e.epicId === requirement.epicId)?.title ?? "—"}
        </p>
      </Card>
    );
  }

  return (
    <Card title="Refine (in review)">
      <form
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          save.mutate();
        }}
        className="space-y-3"
      >
        <FormRow label="Title">
          <input
            className={inputCls}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
          />
        </FormRow>
        <FormRow label="Description">
          <textarea
            className={inputCls}
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </FormRow>
        <FormRow label="Acceptance criteria (one per line)">
          <textarea
            className={inputCls}
            rows={4}
            value={acText}
            onChange={(e) => setAcText(e.target.value)}
          />
        </FormRow>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <FormRow label="Priority">
            <select
              className={inputCls}
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
            >
              <option value="">—</option>
              {PRIORITIES.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </FormRow>
          <FormRow label="Epic">
            <select className={inputCls} value={epicId} onChange={(e) => setEpicId(e.target.value)}>
              <option value="">—</option>
              {epics.map((e) => (
                <option key={e.epicId} value={e.epicId}>
                  {e.title}
                </option>
              ))}
            </select>
          </FormRow>
        </div>
        <button type="submit" className={btnPrimary} disabled={save.isPending}>
          {save.isPending ? "Saving…" : "Save"}
        </button>
        <ErrorNote error={save.error} />
      </form>
    </Card>
  );
}

function Actions({ projectId, requirement }: { projectId: string; requirement: Requirement }) {
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("");
  const transition = useMutation({
    mutationFn: async (action: "start_review" | "send_for_validation" | "reject" | "mark_shipped") => {
      const { data } = await api().POST(
        "/pm/projects/{projectId}/requirements/{reqKey}/transition",
        {
          params: { path: { projectId, reqKey: requirement.reqKey } },
          body: {
            action,
            reason: reason || undefined,
            expectedVersion: requirement.version,
          },
        },
      );
      return required(data);
    },
    onSuccess: () => {
      setReason("");
      invalidateRequirement(queryClient, projectId, requirement.reqKey);
    },
  });

  const status = requirement.status;
  const priorityDiffers =
    Boolean(requirement.proposedPriority) &&
    Boolean(requirement.priority) &&
    requirement.priority !== requirement.proposedPriority;
  const readyForValidation =
    (requirement.acceptanceCriteria ?? []).length > 0 &&
    Boolean(requirement.priority) &&
    Boolean(requirement.epicId);

  const buttons: { label: string; action: Parameters<typeof transition.mutate>[0]; cls: string }[] =
    [];
  if (status === "SUBMITTED") buttons.push({ label: "Start review", action: "start_review", cls: btnPrimary });
  if (status === "IN_REVIEW") {
    buttons.push({ label: "Send for validation", action: "send_for_validation", cls: btnPrimary });
    buttons.push({ label: "Reject", action: "reject", cls: btnDanger });
  }
  if (status === "IN_DEVELOPMENT" || status === "APPROVED") {
    buttons.push({ label: "Mark shipped", action: "mark_shipped", cls: btnPrimary });
  }
  if (buttons.length === 0) return null;

  const needsReason = status === "IN_REVIEW";
  return (
    <Card title="Actions">
      {status === "IN_REVIEW" && !readyForValidation && (
        <p className="mb-2 text-xs text-amber-700">
          Sending for validation needs acceptance criteria, a priority and an epic (save them
          above first).
        </p>
      )}
      {needsReason && (
        <FormRow
          label={
            priorityDiffers
              ? "Reason (the priority differs from the proposed one) / rejection reason"
              : "Reason (required to reject)"
          }
        >
          <input className={inputCls} value={reason} onChange={(e) => setReason(e.target.value)} />
        </FormRow>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {buttons.map((b) => (
          <button
            key={b.action}
            className={b.cls}
            disabled={
              transition.isPending || (b.action === "send_for_validation" && !readyForValidation)
            }
            onClick={() => transition.mutate(b.action)}
          >
            {b.label}
          </button>
        ))}
      </div>
      <ErrorNote error={transition.error} />
    </Card>
  );
}

function SourcesList({ projectId, requirement }: { projectId: string; requirement: Requirement }) {
  const sources = useSources(projectId);
  const ids = requirement.sourceIds ?? [];
  return (
    <Card title="Sources">
      {ids.length === 0 ? (
        <Empty>No sources linked.</Empty>
      ) : (
        <ul className="space-y-1 text-sm">
          {ids.map((id) => {
            const src = sources.data?.find((s) => s.sourceId === id);
            return (
              <li key={id} className="flex items-center gap-2 text-slate-700">
                <Badge tone="slate">{humanize(src?.type ?? "SOURCE")}</Badge>
                <span>{src?.title ?? id}</span>
                {src?.occurredAt && (
                  <span className="text-xs text-slate-400">{fmtDateTime(src.occurredAt)}</span>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

function VerbalValidationForm({
  projectId,
  requirement,
  members,
}: {
  projectId: string;
  requirement: Requirement;
  members: Member[];
}) {
  const queryClient = useQueryClient();
  const [who, setWho] = useState("");
  const [where, setWhere] = useState("");
  const [when, setWhen] = useState("");
  const [note, setNote] = useState("");
  const [businessUserId, setBusinessUserId] = useState("");
  const businessMembers = members.filter((m) => m.projectRole === "BUSINESS");

  const record = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST(
        "/pm/projects/{projectId}/requirements/{reqKey}/verbal-validation",
        {
          params: { path: { projectId, reqKey: requirement.reqKey } },
          body: {
            who,
            where,
            when: when ? new Date(when).toISOString() : undefined,
            note: note || undefined,
            businessUserId: businessUserId || undefined,
            expectedVersion: requirement.version,
          },
        },
      );
      return required(data);
    },
    onSuccess: () => invalidateRequirement(queryClient, projectId, requirement.reqKey),
  });

  return (
    <Card title="Record verbal validation">
      <form
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          record.mutate();
        }}
        className="space-y-3"
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <FormRow label="Who approved">
            <input
              className={inputCls}
              value={who}
              onChange={(e) => setWho(e.target.value)}
              required
            />
          </FormRow>
          <FormRow label="Where (meeting, call…)">
            <input
              className={inputCls}
              value={where}
              onChange={(e) => setWhere(e.target.value)}
              required
            />
          </FormRow>
          <FormRow label="When">
            <input
              type="datetime-local"
              className={inputCls}
              value={when}
              onChange={(e) => setWhen(e.target.value)}
            />
          </FormRow>
          <FormRow label="Business user (to confirm)">
            <select
              className={inputCls}
              value={businessUserId}
              onChange={(e) => setBusinessUserId(e.target.value)}
            >
              <option value="">—</option>
              {businessMembers.map((m) => (
                <option key={m.userId} value={m.userId}>
                  {m.name || m.email || m.userId}
                </option>
              ))}
            </select>
          </FormRow>
        </div>
        <FormRow label="Note">
          <textarea
            className={inputCls}
            rows={2}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </FormRow>
        <button type="submit" className={btnPrimary} disabled={record.isPending}>
          {record.isPending ? "Recording…" : "Record verbal validation"}
        </button>
        <ErrorNote error={record.error} />
      </form>
    </Card>
  );
}

function ChangeRequestForm({ projectId, reqKey }: { projectId: string; reqKey: string }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [description, setDescription] = useState("");
  const [reason, setReason] = useState("");

  const file = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST(
        "/pm/projects/{projectId}/requirements/{reqKey}/change-requests",
        {
          params: { path: { projectId, reqKey } },
          body: { description, reason },
        },
      );
      return required(data);
    },
    onSuccess: () => {
      setDescription("");
      setReason("");
      setOpen(false);
      invalidateRequirement(queryClient, projectId, reqKey);
    },
  });

  return (
    <Card title="Change request">
      {!open ? (
        <button className={btnSecondary} onClick={() => setOpen(true)}>
          File change request
        </button>
      ) : (
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            file.mutate();
          }}
          className="space-y-3"
        >
          <FormRow label="Description">
            <textarea
              className={inputCls}
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              required
            />
          </FormRow>
          <FormRow label="Reason">
            <input
              className={inputCls}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              required
            />
          </FormRow>
          <div className="flex gap-2">
            <button type="submit" className={btnPrimary} disabled={file.isPending}>
              {file.isPending ? "Filing…" : "File change request"}
            </button>
            <button type="button" className={btnSecondary} onClick={() => setOpen(false)}>
              Cancel
            </button>
          </div>
          <ErrorNote error={file.error} />
        </form>
      )}
    </Card>
  );
}

function Breakdown({
  projectId,
  requirement,
  members,
}: {
  projectId: string;
  requirement: Requirement;
  members: Member[];
}) {
  const queryClient = useQueryClient();
  const trace = useQuery({
    queryKey: ["traceability", projectId],
    queryFn: async () => {
      const { data } = await api().GET("/pm/projects/{projectId}/traceability", {
        params: { path: { projectId } },
      });
      return required(data);
    },
  });
  const traceReqs = (trace.data?.requirements ?? []) as unknown as TraceRequirement[];
  const linkedTasks: TraceTask[] = traceReqs.find((r) => r.reqKey === requirement.reqKey)?.tasks ?? [];
  const features = linkedTasks.filter((t) => t.type === "FEATURE");

  const [title, setTitle] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [taskType, setTaskType] = useState<"FEATURE" | "SUBTASK">("FEATURE");
  const [parentKey, setParentKey] = useState("");

  const create = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST("/pm/projects/{projectId}/tasks", {
        params: { path: { projectId } },
        body: {
          type: taskType,
          title,
          assigneeId: assigneeId || undefined,
          dueDate: dueDate || undefined,
          ...(taskType === "FEATURE"
            ? {
                requirementKeys: [requirement.reqKey],
                epicId: requirement.epicId ?? undefined,
              }
            : { parentKey }),
        },
      });
      return required(data);
    },
    onSuccess: () => {
      setTitle("");
      setAssigneeId("");
      setDueDate("");
      setParentKey("");
      void queryClient.invalidateQueries({ queryKey: ["traceability", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["board", projectId] });
    },
  });

  const devMembers = members.filter((m) => m.projectRole === "DEVELOPER" || m.projectRole === "PM");

  return (
    <Card title="Breakdown">
      {linkedTasks.length === 0 ? (
        <Empty>No tasks linked to this requirement yet.</Empty>
      ) : (
        <ul className="space-y-1 text-sm">
          {linkedTasks.map((t) => (
            <li key={t.taskKey} className="flex items-center gap-2">
              <span className="font-mono text-xs text-slate-500">{t.taskKey}</span>
              <Badge tone="slate">{humanize(t.type)}</Badge>
              <span className="text-slate-800">{t.title}</span>
              <TaskStatusChip status={t.status} />
            </li>
          ))}
        </ul>
      )}

      <form
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          create.mutate();
        }}
        className="mt-4 space-y-3 border-t border-slate-100 pt-4"
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <FormRow label="Type">
            <select
              className={inputCls}
              value={taskType}
              onChange={(e) => setTaskType(e.target.value as "FEATURE" | "SUBTASK")}
            >
              <option value="FEATURE">Feature (linked to this requirement)</option>
              <option value="SUBTASK">Subtask (under a feature)</option>
            </select>
          </FormRow>
          {taskType === "SUBTASK" && (
            <FormRow label="Parent feature">
              <select
                className={inputCls}
                value={parentKey}
                onChange={(e) => setParentKey(e.target.value)}
                required
              >
                <option value="">Choose a feature…</option>
                {features.map((f) => (
                  <option key={f.taskKey} value={f.taskKey}>
                    {f.taskKey} — {f.title}
                  </option>
                ))}
              </select>
            </FormRow>
          )}
        </div>
        <FormRow label="Title">
          <input
            className={inputCls}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
          />
        </FormRow>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <FormRow label="Assignee">
            <select
              className={inputCls}
              value={assigneeId}
              onChange={(e) => setAssigneeId(e.target.value)}
            >
              <option value="">Unassigned</option>
              {devMembers.map((m) => (
                <option key={m.userId} value={m.userId}>
                  {m.name || m.email || m.userId}
                </option>
              ))}
            </select>
          </FormRow>
          <FormRow label="Due date">
            <input
              type="date"
              className={inputCls}
              value={dueDate}
              onChange={(e) => setDueDate(e.target.value)}
            />
          </FormRow>
        </div>
        <button type="submit" className={btnPrimary} disabled={create.isPending}>
          {create.isPending ? "Creating…" : `Create ${taskType.toLowerCase()}`}
        </button>
        <ErrorNote error={create.error} />
      </form>
    </Card>
  );
}
