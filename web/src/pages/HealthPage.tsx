import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { FlagBadge, RagBadge, TaskStatusChip } from "../components/Badge";
import { Card, Empty, ErrorNote, Loading } from "../components/Form";
import type { FlagRow } from "../lib/apiTypes";
import { required } from "../lib/errors";
import { fmtDate } from "../lib/format";
import { membersOf, useProjectId, useProjectOverview } from "../lib/useProject";

export default function HealthPage() {
  const projectId = useProjectId();
  const overview = useProjectOverview(projectId);
  const members = membersOf(overview.data);
  const health = useQuery({
    queryKey: ["health", projectId],
    queryFn: async () => {
      const { data } = await api().GET("/pm/projects/{projectId}/health", {
        params: { path: { projectId } },
      });
      return required(data);
    },
  });

  if (health.isLoading) return <Loading />;
  if (health.error) return <ErrorNote error={health.error} />;
  if (!health.data) return null;

  const flags = health.data.flags as unknown as FlagRow[];
  const banner =
    health.data.rag === "RED"
      ? "border-red-300 bg-red-50 text-red-800"
      : health.data.rag === "AMBER"
        ? "border-amber-300 bg-amber-50 text-amber-800"
        : "border-green-300 bg-green-50 text-green-800";

  const memberName = (id?: string | null) => {
    if (!id) return "—";
    const m = members.find((x) => x.userId === id);
    return m?.name || m?.email || id;
  };

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold text-slate-900">Health</h1>
      <div className={`flex items-center gap-3 rounded-md border px-4 py-3 ${banner}`}>
        <RagBadge rag={health.data.rag} />
        <span className="text-sm font-medium">
          Project is {health.data.rag} — {flags.length} open flag{flags.length === 1 ? "" : "s"}.
        </span>
      </div>
      <Card title="Flags (sorted by severity)">
        {flags.length === 0 ? (
          <Empty>No flags. Everything is on track.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs text-slate-500">
                  <th className="py-2 pr-3">Flag</th>
                  <th className="py-2 pr-3">Task</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Assignee</th>
                  <th className="py-2 pr-3">Due</th>
                  <th className="py-2">Slippage</th>
                </tr>
              </thead>
              <tbody>
                {flags.map((f, i) => (
                  <tr key={`${f.taskKey}-${f.flag}-${i}`} className="border-b border-slate-100">
                    <td className="py-2 pr-3">
                      <FlagBadge flag={f.flag} />
                    </td>
                    <td className="py-2 pr-3">
                      <Link
                        to={`/p/${projectId}/tasks/${f.taskKey}`}
                        className="text-slate-900 hover:underline"
                      >
                        <span className="mr-2 font-mono text-xs text-slate-500">{f.taskKey}</span>
                        {f.title}
                      </Link>
                    </td>
                    <td className="py-2 pr-3">
                      <TaskStatusChip status={f.status} />
                    </td>
                    <td className="py-2 pr-3 text-slate-600">{memberName(f.assigneeId)}</td>
                    <td className="py-2 pr-3 text-slate-600">{fmtDate(f.dueDate)}</td>
                    <td className="py-2 text-slate-600">
                      {f.slippageDays ? `${f.slippageDays}d` : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
