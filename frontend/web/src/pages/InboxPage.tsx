import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { Badge, ReqStatusChip } from "../components/Badge";
import { Card, Empty, ErrorNote, Loading } from "../components/Form";
import type { Requirement } from "../lib/apiTypes";
import { required } from "../lib/errors";
import { fmtDateTime, humanize } from "../lib/format";
import { useProjectId } from "../lib/useProject";

const BUCKETS = [
  "DRAFT",
  "PENDING_VALIDATION",
  "APPROVED",
  "IN_DEVELOPMENT",
  "SHIPPED",
  "REJECTED",
] as const;

function useRequirementList(projectId: string, status?: string) {
  return useQuery({
    queryKey: ["requirements", projectId, status ?? "inbox"],
    queryFn: async () => {
      const { data } = await api().GET("/pm/projects/{projectId}/requirements", {
        params: { path: { projectId }, query: status ? { status } : undefined },
      });
      return required(data).requirements;
    },
  });
}

function RequirementRows({
  projectId,
  requirements,
}: {
  projectId: string;
  requirements: Requirement[];
}) {
  if (requirements.length === 0) return <Empty>Nothing here.</Empty>;
  return (
    <ul className="space-y-2">
      {requirements.map((r) => (
        <li key={r.reqKey}>
          <Link
            to={`/p/${projectId}/requirements/${r.reqKey}`}
            className="flex items-center justify-between gap-3 rounded-md border border-slate-200 bg-white p-3 hover:border-slate-400"
          >
            <div className="flex items-center gap-3">
              <span className="font-mono text-xs text-slate-500">{r.reqKey}</span>
              <span className="text-sm text-slate-900">{r.title}</span>
              {r.changePending && <Badge tone="amber">Change pending</Badge>}
            </div>
            <div className="flex items-center gap-3 text-xs text-slate-500">
              <span>{fmtDateTime(r.updatedAt)}</span>
              <ReqStatusChip status={r.status} />
            </div>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Bucket({ projectId, status }: { projectId: string; status: string }) {
  const list = useRequirementList(projectId, status);
  return (
    <Card title={humanize(status)}>
      {list.isLoading && <Loading />}
      <ErrorNote error={list.error} />
      {list.data && <RequirementRows projectId={projectId} requirements={list.data} />}
    </Card>
  );
}

export default function InboxPage() {
  const projectId = useProjectId();
  const inbox = useRequirementList(projectId);

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold text-slate-900">Requirements inbox</h1>
      <Card title="Inbox — submitted and in review, oldest first">
        {inbox.isLoading && <Loading />}
        <ErrorNote error={inbox.error} />
        {inbox.data && <RequirementRows projectId={projectId} requirements={inbox.data} />}
      </Card>
      {BUCKETS.map((status) => (
        <Bucket key={status} projectId={projectId} status={status} />
      ))}
    </div>
  );
}
