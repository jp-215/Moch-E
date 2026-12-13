import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { RagBadge, ReqStatusChip } from "../components/Badge";
import { Card, Empty, ErrorNote, Loading } from "../components/Form";
import type { DeadlineChange, StatusEpic } from "../lib/apiTypes";
import { required } from "../lib/errors";
import { fmtDate, fmtDateTime } from "../lib/format";
import { useProjectId } from "../lib/useProject";

export default function EpicStatusPage() {
  const projectId = useProjectId();
  const status = useQuery({
    queryKey: ["status", projectId],
    queryFn: async () => {
      const { data } = await api().GET("/projects/{projectId}/status", {
        params: { path: { projectId } },
      });
      return required(data);
    },
  });

  if (status.isLoading) return <Loading />;
  if (status.error) return <ErrorNote error={status.error} />;
  if (!status.data) return null;

  const epics = status.data.epics as unknown as StatusEpic[];
  const deadlineChanges = status.data.recentDeadlineChanges as unknown as DeadlineChange[];

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold text-slate-900">Epic status</h1>
      {epics.length === 0 && <Empty>No epics yet.</Empty>}

      {epics.map((epic) => (
        <Card key={epic.epicId} title={epic.title ?? epic.epicId}>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <section>
              <h3 className="text-xs font-semibold uppercase text-green-700">Shipped</h3>
              {epic.shipped.length === 0 ? (
                <p className="mt-1 text-sm text-slate-400">Nothing shipped yet.</p>
              ) : (
                <ul className="mt-1 space-y-1 text-sm text-slate-800">
                  {epic.shipped.map((r) => (
                    <li key={r.reqKey}>{r.title}</li>
                  ))}
                </ul>
              )}
            </section>

            <section>
              <h3 className="text-xs font-semibold uppercase text-blue-700">In progress</h3>
              {epic.inProgress.length === 0 ? (
                <p className="mt-1 text-sm text-slate-400">Nothing in progress.</p>
              ) : (
                <ul className="mt-1 space-y-2 text-sm">
                  {epic.inProgress.map((r) => (
                    <li key={r.reqKey}>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-slate-900">{r.title}</span>
                        <RagBadge rag={r.health} />
                      </div>
                      <p className="text-xs text-slate-500">
                        Target: {fmtDate(r.targetDate)}
                      </p>
                      {(r.blockers ?? []).map((b, i) => (
                        <p key={i} className="text-xs text-red-700">
                          Needs {b.neededFrom ?? "someone"}: {b.summary}
                        </p>
                      ))}
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section>
              <h3 className="text-xs font-semibold uppercase text-slate-500">Yet to ship</h3>
              {epic.yetToShip.length === 0 ? (
                <p className="mt-1 text-sm text-slate-400">Nothing waiting.</p>
              ) : (
                <ul className="mt-1 space-y-1 text-sm">
                  {epic.yetToShip.map((r) => (
                    <li key={r.reqKey} className="flex flex-wrap items-center gap-2">
                      <span className="text-slate-800">{r.title}</span>
                      <ReqStatusChip status={r.status} />
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </Card>
      ))}

      <Card title="Recent deadline changes (last 14 days)">
        {deadlineChanges.length === 0 ? (
          <Empty>No deadline changes.</Empty>
        ) : (
          <ul className="space-y-1 text-sm">
            {deadlineChanges.map((c, i) => (
              <li key={i}>
                <span className="text-slate-900">{c.title ?? c.taskKey}</span>
                <span className="ml-2 text-slate-600">
                  {fmtDate(c.from)} → {fmtDate(c.to)}
                </span>
                {c.reason && <span className="ml-2 text-xs text-slate-500">({c.reason})</span>}
                <span className="ml-2 text-xs text-slate-400">{fmtDateTime(c.changedAt)}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
