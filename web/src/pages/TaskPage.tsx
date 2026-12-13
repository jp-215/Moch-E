import { useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { Badge, FlagBadge, ReqStatusChip, TaskStatusChip } from "../components/Badge";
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
  TASK_STATUSES,
  type BlockerRow,
  type LinkedRequirement,
  type TaskDetail,
  type TaskUpdateRow,
  type TimelineRow,
} from "../lib/apiTypes";
import { required } from "../lib/errors";
import { fmtDate, fmtDateTime, humanize } from "../lib/format";
import { membersOf, useProjectId, useProjectOverview } from "../lib/useProject";

const FORWARD: Record<string, { to: string; label: string } | undefined> = {
  TODO: { to: "IN_PROGRESS", label: "Start" },
  IN_PROGRESS: { to: "IN_REVIEW", label: "To review" },
  IN_REVIEW: { to: "DONE", label: "Done" },
};

export default function TaskPage() {
  const projectId = useProjectId();
  const { taskKey } = useParams<{ taskKey: string }>();
  if (!taskKey) throw new Error("Missing taskKey in the route.");
  const { activeRole } = useAuth();
  const queryClient = useQueryClient();
  const overview = useProjectOverview(projectId);
  const members = membersOf(overview.data);
  const [warnings, setWarnings] = useState<string[]>([]);

  const detail = useQuery({
    queryKey: ["task", projectId, taskKey],
    queryFn: async (): Promise<TaskDetail> => {
      const { data } = await api().GET("/dev/projects/{projectId}/tasks/{taskKey}", {
        params: { path: { projectId, taskKey } },
      });
      return required(data);
    },
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["task", projectId, taskKey] });
    void queryClient.invalidateQueries({ queryKey: ["board", projectId] });
    void queryClient.invalidateQueries({ queryKey: ["my-tasks"] });
  };

  const transition = useMutation({
    mutationFn: async (toStatus: string) => {
      const { data } = await api().POST("/dev/projects/{projectId}/tasks/{taskKey}/transition", {
        params: { path: { projectId, taskKey } },
        body: { toStatus, expectedVersion: version() },
      });
      return required(data);
    },
    onSuccess: (data) => {
      setWarnings(data.warnings ?? []);
      invalidate();
    },
  });

  function version(): number | undefined {
    const v = detail.data?.task["version"];
    return typeof v === "number" ? v : undefined;
  }

  if (detail.isLoading) return <Loading />;
  if (detail.error) return <ErrorNote error={detail.error} />;
  if (!detail.data) return null;

  const task = detail.data.task;
  const requirements = detail.data.requirements as unknown as LinkedRequirement[];
  const updates = detail.data.updates as unknown as TaskUpdateRow[];
  const blockers = detail.data.blockers as unknown as BlockerRow[];
  const timeline = detail.data.timeline as unknown as TimelineRow[];
  const openBlockers = blockers.filter((b) => !b.resolvedAt);
  const flags = Array.isArray(task["flags"]) ? (task["flags"] as unknown[]).map(String) : [];
  const forward = FORWARD[task.status];
  const assignee = members.find((m) => m.userId === task.assigneeId);
  const changePending = requirements.some((r) => r.changePending);

  const memberName = (id?: string | null) => {
    if (!id) return "—";
    const m = members.find((x) => x.userId === id);
    return m?.name || m?.email || id;
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">
          <span className="mr-2 font-mono text-sm text-slate-500">{task.taskKey}</span>
          {task.title}
        </h1>
        <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-slate-600">
          <TaskStatusChip status={task.status} />
          {task.type && <Badge tone="slate">{humanize(String(task.type))}</Badge>}
          {flags.map((f) => (
            <FlagBadge key={f} flag={f} />
          ))}
          <span>Assignee: {assignee?.name || assignee?.email || task.assigneeId || "—"}</span>
          <span>Due: {fmtDate(task.dueDate)}</span>
          {typeof task["priority"] === "string" && <span>Priority: {String(task["priority"])}</span>}
          {typeof task["estimate"] === "string" && <span>Estimate: {String(task["estimate"])}</span>}
        </div>
        {typeof task["description"] === "string" && task["description"] !== "" && (
          <p className="mt-2 whitespace-pre-wrap text-sm text-slate-700">
            {String(task["description"])}
          </p>
        )}
      </div>

      {changePending && (
        <p className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-800">
          Scope change pending — a change request is open on a linked requirement. Check with your
          PM before building further.
        </p>
      )}

      {requirements.length > 0 && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {requirements.map((r) => (
            <Card key={r.reqKey} title={`Requirement ${r.reqKey}`}>
              <div className="flex items-center gap-2">
                <span className="text-sm font-medium text-slate-900">{r.title}</span>
                <ReqStatusChip status={r.status} />
                {r.changePending && <Badge tone="amber">Scope change pending</Badge>}
              </div>
              {(r.acceptanceCriteria ?? []).length > 0 ? (
                <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700">
                  {(r.acceptanceCriteria ?? []).map((ac, i) => (
                    <li key={i}>{ac}</li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-sm text-slate-500">No acceptance criteria.</p>
              )}
            </Card>
          ))}
        </div>
      )}

      <Card title="Move">
        <div className="flex flex-wrap items-center gap-2">
          {forward ? (
            <button
              className={btnPrimary}
              disabled={transition.isPending}
              onClick={() => transition.mutate(forward.to)}
            >
              {forward.label}
            </button>
          ) : (
            <p className="text-sm text-slate-500">
              No forward transition from {humanize(task.status)}.
            </p>
          )}
        </div>
        {warnings.length > 0 && (
          <ul className="mt-2 space-y-1">
            {warnings.map((w, i) => (
              <li key={i} className="text-sm text-amber-700">
                {w}
              </li>
            ))}
          </ul>
        )}
        <ErrorNote error={transition.error} />
      </Card>

      {activeRole === "PM" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <OverrideForm projectId={projectId} taskKey={taskKey} version={version()} onDone={invalidate} />
          <DueDateForm projectId={projectId} taskKey={taskKey} version={version()} onDone={invalidate} />
        </div>
      )}

      <UpdateForm projectId={projectId} taskKey={taskKey} onDone={invalidate} />

      <Card title="Updates">
        {updates.length === 0 ? (
          <Empty>No updates posted.</Empty>
        ) : (
          <ul className="space-y-3">
            {updates.map((u, i) => (
              <li key={i} className="border-b border-slate-100 pb-2 text-sm last:border-0">
                <div className="flex items-center gap-2 text-xs text-slate-500">
                  <span>{memberName(u.authorId)}</span>
                  <span>{fmtDateTime(u.createdAt)}</span>
                  {typeof u.percentComplete === "number" && (
                    <Badge tone="blue">{u.percentComplete}%</Badge>
                  )}
                </div>
                <p className="mt-1 text-slate-800">{u.text}</p>
                {u.nextSteps && (
                  <p className="mt-1 text-xs text-slate-600">Next: {u.nextSteps}</p>
                )}
                {u.risks && <p className="mt-1 text-xs text-red-600">Risks: {u.risks}</p>}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Blockers">
        {blockers.length === 0 && <Empty>No blockers.</Empty>}
        {blockers.length > 0 && (
          <ul className="space-y-2">
            {blockers.map((b) => (
              <li
                key={b.blockerId}
                className="flex items-start justify-between gap-3 rounded-md border border-slate-200 p-2.5 text-sm"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <Badge tone={b.resolvedAt ? "green" : "red"}>
                      {b.resolvedAt ? "Resolved" : "Open"}
                    </Badge>
                    {b.severity && <Badge tone="slate">{humanize(b.severity)}</Badge>}
                    {b.neededFrom && (
                      <span className="text-xs text-slate-500">needs {b.neededFrom}</span>
                    )}
                  </div>
                  <p className="mt-1 text-slate-800">{b.description}</p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    Raised {fmtDateTime(b.raisedAt)}
                    {b.resolvedAt && ` · resolved ${fmtDateTime(b.resolvedAt)}`}
                    {b.resolution && ` — ${b.resolution}`}
                  </p>
                </div>
                {!b.resolvedAt && (
                  <ResolveBlockerButton
                    projectId={projectId}
                    taskKey={taskKey}
                    blockerId={b.blockerId}
                    onDone={invalidate}
                  />
                )}
              </li>
            ))}
          </ul>
        )}
        <RaiseBlockerForm projectId={projectId} taskKey={taskKey} onDone={invalidate} />
        {openBlockers.length > 0 && (
          <p className="mt-2 text-xs text-slate-500">
            Resolving the last open blocker restores the previous status.
          </p>
        )}
      </Card>

      <LinkPrForm projectId={projectId} taskKey={taskKey} onDone={invalidate} />

      <Card title="Timeline">
        {timeline.length === 0 ? (
          <Empty>No activity yet.</Empty>
        ) : (
          <ul className="space-y-1.5">
            {timeline.map((t, i) => (
              <li key={i} className="flex items-baseline gap-3 text-sm">
                <span className="w-36 shrink-0 text-xs text-slate-500">{fmtDateTime(t.at)}</span>
                <span className="shrink-0 font-mono text-xs text-slate-400">{t.type}</span>
                <span className="text-slate-800">{t.summary}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function OverrideForm({
  projectId,
  taskKey,
  version,
  onDone,
}: {
  projectId: string;
  taskKey: string;
  version?: number;
  onDone: () => void;
}) {
  const [toStatus, setToStatus] = useState("TODO");
  const [reason, setReason] = useState("");
  const override = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST("/pm/projects/{projectId}/tasks/{taskKey}/override", {
        params: { path: { projectId, taskKey } },
        body: { toStatus, reason, expectedVersion: version },
      });
      return required(data);
    },
    onSuccess: () => {
      setReason("");
      onDone();
    },
  });

  return (
    <Card title="Override status (PM)">
      <form
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          override.mutate();
        }}
        className="space-y-3"
      >
        <FormRow label="New status">
          <select
            className={inputCls}
            value={toStatus}
            onChange={(e) => setToStatus(e.target.value)}
          >
            {TASK_STATUSES.map((s) => (
              <option key={s} value={s}>
                {humanize(s)}
              </option>
            ))}
          </select>
        </FormRow>
        <FormRow label="Reason (required)">
          <input
            className={inputCls}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            required
          />
        </FormRow>
        <button type="submit" className={btnDanger} disabled={override.isPending}>
          {override.isPending ? "Overriding…" : "Override"}
        </button>
        <ErrorNote error={override.error} />
      </form>
    </Card>
  );
}

function DueDateForm({
  projectId,
  taskKey,
  version,
  onDone,
}: {
  projectId: string;
  taskKey: string;
  version?: number;
  onDone: () => void;
}) {
  const [dueDate, setDueDate] = useState("");
  const [reason, setReason] = useState("");
  const change = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST("/pm/projects/{projectId}/tasks/{taskKey}/due-date", {
        params: { path: { projectId, taskKey } },
        body: { dueDate, reason, expectedVersion: version ?? 1 },
      });
      return required(data);
    },
    onSuccess: () => {
      setDueDate("");
      setReason("");
      onDone();
    },
  });

  return (
    <Card title="Change due date (PM)">
      <form
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          change.mutate();
        }}
        className="space-y-3"
      >
        <FormRow label="New due date">
          <input
            type="date"
            className={inputCls}
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
            required
          />
        </FormRow>
        <FormRow label="Reason (required)">
          <input
            className={inputCls}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            required
          />
        </FormRow>
        <button type="submit" className={btnPrimary} disabled={change.isPending}>
          {change.isPending ? "Changing…" : "Change due date"}
        </button>
        <ErrorNote error={change.error} />
      </form>
    </Card>
  );
}

function UpdateForm({
  projectId,
  taskKey,
  onDone,
}: {
  projectId: string;
  taskKey: string;
  onDone: () => void;
}) {
  const [text, setText] = useState("");
  const [percent, setPercent] = useState("");
  const [nextSteps, setNextSteps] = useState("");
  const [risks, setRisks] = useState("");
  const post = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST("/dev/projects/{projectId}/tasks/{taskKey}/updates", {
        params: { path: { projectId, taskKey } },
        body: {
          text,
          percentComplete: percent === "" ? undefined : Number(percent),
          nextSteps: nextSteps || undefined,
          risks: risks || undefined,
        },
      });
      return required(data);
    },
    onSuccess: () => {
      setText("");
      setPercent("");
      setNextSteps("");
      setRisks("");
      onDone();
    },
  });

  return (
    <Card title="Post update">
      <form
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          post.mutate();
        }}
        className="space-y-3"
      >
        <FormRow label="Update">
          <textarea
            className={inputCls}
            rows={2}
            value={text}
            onChange={(e) => setText(e.target.value)}
            required
          />
        </FormRow>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <FormRow label="% complete">
            <input
              type="number"
              min={0}
              max={100}
              className={inputCls}
              value={percent}
              onChange={(e) => setPercent(e.target.value)}
            />
          </FormRow>
          <FormRow label="Next steps">
            <input
              className={inputCls}
              value={nextSteps}
              onChange={(e) => setNextSteps(e.target.value)}
            />
          </FormRow>
          <FormRow label="Risks">
            <input className={inputCls} value={risks} onChange={(e) => setRisks(e.target.value)} />
          </FormRow>
        </div>
        <button type="submit" className={btnPrimary} disabled={post.isPending}>
          {post.isPending ? "Posting…" : "Post update"}
        </button>
        <ErrorNote error={post.error} />
      </form>
    </Card>
  );
}

function RaiseBlockerForm({
  projectId,
  taskKey,
  onDone,
}: {
  projectId: string;
  taskKey: string;
  onDone: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [description, setDescription] = useState("");
  const [severity, setSeverity] = useState("MEDIUM");
  const [neededFrom, setNeededFrom] = useState<"PM" | "BUSINESS" | "EXTERNAL" | "DEV">("PM");
  const raise = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST("/dev/projects/{projectId}/tasks/{taskKey}/blockers", {
        params: { path: { projectId, taskKey } },
        body: { description, severity, neededFrom },
      });
      return required(data);
    },
    onSuccess: () => {
      setDescription("");
      setOpen(false);
      onDone();
    },
  });

  if (!open) {
    return (
      <button className={`${btnSecondary} mt-3`} onClick={() => setOpen(true)}>
        Raise blocker
      </button>
    );
  }
  return (
    <form
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        raise.mutate();
      }}
      className="mt-3 space-y-3 border-t border-slate-100 pt-3"
    >
      <FormRow label="What is blocking you?">
        <textarea
          className={inputCls}
          rows={2}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          required
        />
      </FormRow>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <FormRow label="Severity">
          <select
            className={inputCls}
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
          >
            <option value="LOW">Low</option>
            <option value="MEDIUM">Medium</option>
            <option value="HIGH">High</option>
          </select>
        </FormRow>
        <FormRow label="Needed from">
          <select
            className={inputCls}
            value={neededFrom}
            onChange={(e) => setNeededFrom(e.target.value as "PM" | "BUSINESS" | "EXTERNAL" | "DEV")}
          >
            <option value="PM">PM</option>
            <option value="BUSINESS">Business</option>
            <option value="EXTERNAL">External</option>
            <option value="DEV">Dev</option>
          </select>
        </FormRow>
      </div>
      <div className="flex gap-2">
        <button type="submit" className={btnPrimary} disabled={raise.isPending}>
          {raise.isPending ? "Raising…" : "Raise blocker"}
        </button>
        <button type="button" className={btnSecondary} onClick={() => setOpen(false)}>
          Cancel
        </button>
      </div>
      <ErrorNote error={raise.error} />
    </form>
  );
}

function ResolveBlockerButton({
  projectId,
  taskKey,
  blockerId,
  onDone,
}: {
  projectId: string;
  taskKey: string;
  blockerId: string;
  onDone: () => void;
}) {
  const resolve = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST(
        "/dev/projects/{projectId}/tasks/{taskKey}/blockers/{blockerId}/resolve",
        {
          params: { path: { projectId, taskKey, blockerId } },
          body: {},
        },
      );
      return required(data);
    },
    onSuccess: onDone,
  });
  return (
    <div className="shrink-0">
      <button className={btnSecondary} disabled={resolve.isPending} onClick={() => resolve.mutate()}>
        {resolve.isPending ? "Resolving…" : "Resolve"}
      </button>
      <ErrorNote error={resolve.error} />
    </div>
  );
}

function LinkPrForm({
  projectId,
  taskKey,
  onDone,
}: {
  projectId: string;
  taskKey: string;
  onDone: () => void;
}) {
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const link = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST("/dev/projects/{projectId}/tasks/{taskKey}/links", {
        params: { path: { projectId, taskKey } },
        body: { kind: "pr", url, title: title || undefined },
      });
      return required(data);
    },
    onSuccess: () => {
      setUrl("");
      setTitle("");
      onDone();
    },
  });

  return (
    <Card title="Link a PR">
      <form
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          link.mutate();
        }}
        className="grid grid-cols-1 gap-3 sm:grid-cols-3"
      >
        <FormRow label="PR URL">
          <input
            type="url"
            className={inputCls}
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            required
          />
        </FormRow>
        <FormRow label="Title">
          <input className={inputCls} value={title} onChange={(e) => setTitle(e.target.value)} />
        </FormRow>
        <div className="flex items-end">
          <button type="submit" className={btnPrimary} disabled={link.isPending}>
            {link.isPending ? "Linking…" : "Link PR"}
          </button>
        </div>
      </form>
      <ErrorNote error={link.error} />
    </Card>
  );
}
