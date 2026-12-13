import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { Badge, ReqStatusChip, TaskStatusChip } from "../components/Badge";
import { Empty, ErrorNote, Loading } from "../components/Form";
import type { TraceRequirement } from "../lib/apiTypes";
import { required } from "../lib/errors";
import { humanize } from "../lib/format";
import { useProjectId } from "../lib/useProject";

export default function TraceabilityPage() {
  const projectId = useProjectId();
  const trace = useQuery({
    queryKey: ["traceability", projectId],
    queryFn: async () => {
      const { data } = await api().GET("/pm/projects/{projectId}/traceability", {
        params: { path: { projectId } },
      });
      return required(data);
    },
  });

  if (trace.isLoading) return <Loading />;
  if (trace.error) return <ErrorNote error={trace.error} />;
  const requirements = (trace.data?.requirements ?? []) as unknown as TraceRequirement[];

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold text-slate-900">Traceability</h1>
      {requirements.length === 0 && <Empty>No requirements yet.</Empty>}
      {requirements.map((req) => (
        <section key={req.reqKey} className="rounded-md border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to={`/p/${projectId}/requirements/${req.reqKey}`}
              className="font-medium text-slate-900 hover:underline"
            >
              <span className="mr-2 font-mono text-xs text-slate-500">{req.reqKey}</span>
              {req.title}
            </Link>
            <ReqStatusChip status={req.status} />
            {(req.versions ?? []).length > 0 && (
              <span className="text-xs text-slate-500">
                {(req.versions ?? []).map((v) => `v${v.versionNumber ?? "?"}`).join(", ")}
              </span>
            )}
          </div>
          {(req.tasks ?? []).length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">No tasks yet.</p>
          ) : (
            <ul className="mt-3 space-y-1.5 border-l-2 border-slate-100 pl-4">
              {(req.tasks ?? []).map((t) => (
                <li key={t.taskKey} className="flex flex-wrap items-center gap-2 text-sm">
                  <Link
                    to={`/p/${projectId}/tasks/${t.taskKey}`}
                    className="text-slate-900 hover:underline"
                  >
                    <span className="mr-1 font-mono text-xs text-slate-500">{t.taskKey}</span>
                    {t.title}
                  </Link>
                  <Badge tone="slate">{humanize(t.type)}</Badge>
                  <TaskStatusChip status={t.status} />
                  {(t.prs ?? []).map((pr, i) =>
                    pr.url ? (
                      <a
                        key={i}
                        href={pr.url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-xs text-blue-700 hover:underline"
                      >
                        {pr.merged ? "✓ " : ""}
                        {pr.title || "PR"}
                      </a>
                    ) : (
                      <span key={i} className="text-xs text-slate-500">
                        {pr.merged ? "✓ " : ""}
                        {pr.title || "PR"}
                      </span>
                    ),
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}
    </div>
  );
}
