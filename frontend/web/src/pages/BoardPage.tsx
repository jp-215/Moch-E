import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { Badge, FlagBadge } from "../components/Badge";
import { ErrorNote, inputCls, Loading } from "../components/Form";
import { TASK_STATUSES, TASK_TYPES, type Member } from "../lib/apiTypes";
import { required } from "../lib/errors";
import { fmtDate, humanize } from "../lib/format";
import { membersOf, useProjectId, useProjectOverview } from "../lib/useProject";

export default function BoardPage() {
  const projectId = useProjectId();
  const overview = useProjectOverview(projectId);
  const members = membersOf(overview.data);
  const epics = overview.data?.epics ?? [];

  const [epicId, setEpicId] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const [type, setType] = useState("");

  const board = useQuery({
    queryKey: ["board", projectId, epicId, assigneeId, type],
    queryFn: async () => {
      const { data } = await api().GET("/dev/projects/{projectId}/board", {
        params: {
          path: { projectId },
          query: {
            ...(epicId ? { epicId } : {}),
            ...(assigneeId ? { assigneeId } : {}),
            ...(type ? { type } : {}),
          },
        },
      });
      return required(data).columns;
    },
  });

  const memberName = (id?: string | null) => {
    if (!id) return null;
    const m = members.find((x: Member) => x.userId === id);
    return m?.name || m?.email || id;
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold text-slate-900">Board</h1>
        <select
          aria-label="Filter by epic"
          className={`${inputCls} w-auto`}
          value={epicId}
          onChange={(e) => setEpicId(e.target.value)}
        >
          <option value="">All epics</option>
          {epics.map((e) => (
            <option key={e.epicId} value={e.epicId}>
              {e.title}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter by assignee"
          className={`${inputCls} w-auto`}
          value={assigneeId}
          onChange={(e) => setAssigneeId(e.target.value)}
        >
          <option value="">All assignees</option>
          {members.map((m) => (
            <option key={m.userId} value={m.userId}>
              {m.name || m.email || m.userId}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter by type"
          className={`${inputCls} w-auto`}
          value={type}
          onChange={(e) => setType(e.target.value)}
        >
          <option value="">All types</option>
          {TASK_TYPES.map((t) => (
            <option key={t} value={t}>
              {humanize(t)}
            </option>
          ))}
        </select>
      </div>

      {board.isLoading && <Loading />}
      <ErrorNote error={board.error} />
      {board.data && (
        <div className="overflow-x-auto pb-2">
          <div className="flex min-w-max gap-3">
            {TASK_STATUSES.map((status) => {
              const cards = board.data[status] ?? [];
              return (
                <div key={status} className="w-64 shrink-0 rounded-md bg-slate-100 p-2">
                  <h2 className="mb-2 px-1 text-xs font-semibold uppercase text-slate-500">
                    {humanize(status)} <span className="text-slate-400">({cards.length})</span>
                  </h2>
                  <div className="space-y-2">
                    {cards.map((card) => (
                      <Link
                        key={card.taskKey}
                        to={`/p/${projectId}/tasks/${card.taskKey}`}
                        className="block rounded-md border border-slate-200 bg-white p-2.5 hover:border-slate-400"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-mono text-xs text-slate-500">{card.taskKey}</span>
                          {card.type && (
                            <span className="text-[10px] uppercase text-slate-400">
                              {card.type}
                            </span>
                          )}
                        </div>
                        <p className="mt-1 text-sm text-slate-900">{card.title}</p>
                        {card.scopeChangePending && (
                          <p className="mt-1 rounded bg-amber-100 px-1.5 py-0.5 text-[11px] text-amber-800">
                            Scope change pending
                          </p>
                        )}
                        <div className="mt-1 flex flex-wrap items-center gap-1">
                          {(card.flags ?? []).map((f) => (
                            <FlagBadge key={f} flag={f} />
                          ))}
                        </div>
                        <div className="mt-1 flex items-center justify-between text-xs text-slate-500">
                          <span>{memberName(card.assigneeId) ?? "Unassigned"}</span>
                          {card.dueDate && <Badge tone="slate">{fmtDate(card.dueDate)}</Badge>}
                        </div>
                      </Link>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
