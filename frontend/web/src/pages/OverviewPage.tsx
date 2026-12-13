import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { RagBadge } from "../components/Badge";
import { btnPrimary, Card, Empty, ErrorNote, FormRow, inputCls, Loading } from "../components/Form";
import { required } from "../lib/errors";
import { fmtDate, humanize } from "../lib/format";
import { membersOf, useProjectId, useProjectOverview } from "../lib/useProject";

export default function OverviewPage() {
  const projectId = useProjectId();
  const { activeRole } = useAuth();
  const overview = useProjectOverview(projectId);
  const members = membersOf(overview.data);

  if (overview.isLoading) return <Loading />;
  if (overview.error) return <ErrorNote error={overview.error} />;
  if (!overview.data) return null;

  const { project, rag, epics } = overview.data;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">
            {project.name} <span className="ml-1 text-sm text-slate-500">{project.key}</span>
          </h1>
          {typeof project["description"] === "string" && project["description"] !== "" && (
            <p className="mt-1 text-sm text-slate-600">{String(project["description"])}</p>
          )}
          <p className="mt-1 text-xs text-slate-500">
            Timezone: {String(project["timezone"] ?? "UTC")}
          </p>
        </div>
        <RagBadge rag={rag} />
      </div>

      <Card title="Epics">
        {epics.length === 0 ? (
          <Empty>No epics yet.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs text-slate-500">
                  <th className="py-2 pr-3">Epic</th>
                  <th className="py-2 pr-3">Tasks</th>
                  <th className="py-2 pr-3">% done</th>
                  <th className="py-2 pr-3">Next due</th>
                  <th className="py-2 pr-3">Target</th>
                  <th className="py-2">Health</th>
                </tr>
              </thead>
              <tbody>
                {epics.map((epic) => {
                  const total = Object.values(epic.counts).reduce((a, b) => a + b, 0);
                  const breakdown = Object.entries(epic.counts)
                    .map(([s, n]) => `${humanize(s)}: ${n}`)
                    .join(" · ");
                  return (
                    <tr key={epic.epicId} className="border-b border-slate-100">
                      <td className="py-2 pr-3 font-medium text-slate-900">{epic.title}</td>
                      <td className="py-2 pr-3 text-slate-600">
                        {total}
                        {breakdown && (
                          <span className="ml-2 text-xs text-slate-400">{breakdown}</span>
                        )}
                      </td>
                      <td className="py-2 pr-3 text-slate-600">{epic.percentDone}%</td>
                      <td className="py-2 pr-3 text-slate-600">{fmtDate(epic.nextDueDate)}</td>
                      <td className="py-2 pr-3 text-slate-600">{fmtDate(epic.targetDate)}</td>
                      <td className="py-2">
                        <RagBadge rag={epic.health} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card title="Members">
        {members.length === 0 ? (
          <Empty>No members yet.</Empty>
        ) : (
          <ul className="space-y-1">
            {members.map((m) => (
              <li key={m.userId} className="flex items-center gap-3 text-sm">
                <span className="text-slate-900">{m.name || m.email || m.userId}</span>
                {m.email && m.name && <span className="text-xs text-slate-500">{m.email}</span>}
                <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">
                  {m.projectRole}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {activeRole === "PM" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <InviteMemberForm projectId={projectId} />
          <CreateEpicForm projectId={projectId} />
        </div>
      )}
    </div>
  );
}

function InviteMemberForm({ projectId }: { projectId: string }) {
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [role, setRole] = useState<"PM" | "DEVELOPER" | "BUSINESS">("DEVELOPER");

  const invite = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST("/pm/projects/{projectId}/members", {
        params: { path: { projectId } },
        body: { email, name: name || undefined, projectRole: role },
      });
      return required(data);
    },
    onSuccess: () => {
      setEmail("");
      setName("");
      void queryClient.invalidateQueries({ queryKey: ["project", projectId, "overview"] });
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    invite.mutate();
  }

  return (
    <Card title="Invite member">
      <form onSubmit={submit} className="space-y-3">
        <FormRow label="Email">
          <input
            type="email"
            className={inputCls}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </FormRow>
        <FormRow label="Name">
          <input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} />
        </FormRow>
        <FormRow label="Role">
          <select
            className={inputCls}
            value={role}
            onChange={(e) => setRole(e.target.value as "PM" | "DEVELOPER" | "BUSINESS")}
          >
            <option value="PM">PM</option>
            <option value="DEVELOPER">DEVELOPER</option>
            <option value="BUSINESS">BUSINESS</option>
          </select>
        </FormRow>
        <button type="submit" className={btnPrimary} disabled={invite.isPending}>
          {invite.isPending ? "Inviting…" : "Invite"}
        </button>
        <ErrorNote error={invite.error} />
      </form>
    </Card>
  );
}

function CreateEpicForm({ projectId }: { projectId: string }) {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [targetDate, setTargetDate] = useState("");

  const create = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST("/pm/projects/{projectId}/epics", {
        params: { path: { projectId } },
        body: {
          title,
          description: description || undefined,
          targetDate: targetDate || null,
        },
      });
      return required(data);
    },
    onSuccess: () => {
      setTitle("");
      setDescription("");
      setTargetDate("");
      void queryClient.invalidateQueries({ queryKey: ["project", projectId, "overview"] });
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    create.mutate();
  }

  return (
    <Card title="Create epic">
      <form onSubmit={submit} className="space-y-3">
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
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </FormRow>
        <FormRow label="Target date">
          <input
            type="date"
            className={inputCls}
            value={targetDate}
            onChange={(e) => setTargetDate(e.target.value)}
          />
        </FormRow>
        <button type="submit" className={btnPrimary} disabled={create.isPending}>
          {create.isPending ? "Creating…" : "Create epic"}
        </button>
        <ErrorNote error={create.error} />
      </form>
    </Card>
  );
}
