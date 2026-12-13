import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { Badge } from "../components/Badge";
import { Card, Empty, ErrorNote, Loading } from "../components/Form";
import type {
  GovActivityRow,
  GovChangeRequest,
  GovPendingValidation,
  GovUnackedReport,
  GovUnapprovedTask,
  GovVerbalApproval,
} from "../lib/apiTypes";
import { required } from "../lib/errors";
import { fmtDate, fmtDateTime } from "../lib/format";
import { useProjectId } from "../lib/useProject";

export default function GovernancePage() {
  const projectId = useProjectId();
  const governance = useQuery({
    queryKey: ["governance", projectId],
    queryFn: async () => {
      const { data } = await api().GET("/pm/projects/{projectId}/governance", {
        params: { path: { projectId } },
      });
      return required(data);
    },
  });

  if (governance.isLoading) return <Loading />;
  if (governance.error) return <ErrorNote error={governance.error} />;
  if (!governance.data) return null;

  const q = governance.data;
  const pendingValidations = q.pendingValidations as unknown as GovPendingValidation[];
  const verbal = q.unconfirmedVerbalApprovals as unknown as GovVerbalApproval[];
  const changeRequests = q.openChangeRequests as unknown as GovChangeRequest[];
  const deadlineChanges = q.recentDeadlineChanges as unknown as GovActivityRow[];
  const overrides = q.recentOverrides as unknown as GovActivityRow[];
  const unapproved = q.tasksOnUnapprovedScope as unknown as GovUnapprovedTask[];
  const unacked = q.unacknowledgedReports as unknown as GovUnackedReport[];

  const reqLink = (reqKey: string) => `/p/${projectId}/requirements/${reqKey}`;

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold text-slate-900">Governance queue</h1>

      <Card title="Pending validations">
        {pendingValidations.length === 0 ? (
          <Empty>None.</Empty>
        ) : (
          <ul className="space-y-1 text-sm">
            {pendingValidations.map((r) => (
              <li key={r.reqKey}>
                <Link to={reqLink(r.reqKey)} className="text-slate-900 hover:underline">
                  <span className="mr-2 font-mono text-xs text-slate-500">{r.reqKey}</span>
                  {r.title}
                </Link>
                <span className="ml-2 text-xs text-slate-500">since {fmtDateTime(r.since)}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Unconfirmed verbal approvals">
        {verbal.length === 0 ? (
          <Empty>None.</Empty>
        ) : (
          <ul className="space-y-1 text-sm">
            {verbal.map((v, i) => (
              <li key={`${v.reqKey}-${i}`} className="flex flex-wrap items-center gap-2">
                <Link to={reqLink(v.reqKey)} className="text-slate-900 hover:underline">
                  <span className="mr-2 font-mono text-xs text-slate-500">{v.reqKey}</span>
                  {v.title}
                </Link>
                <span className="text-xs text-slate-500">
                  by {v.validator ?? "?"} · recorded {fmtDateTime(v.recordedAt)} ·{" "}
                  {v.businessDaysOld ?? 0} business day{v.businessDaysOld === 1 ? "" : "s"} old
                </span>
                {v.overdue && <Badge tone="red">Overdue</Badge>}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Open change requests">
        {changeRequests.length === 0 ? (
          <Empty>None.</Empty>
        ) : (
          <ul className="space-y-2 text-sm">
            {changeRequests.map((cr, i) => (
              <li key={`${cr.reqKey}-${cr.crId ?? i}`}>
                <Link to={reqLink(cr.reqKey)} className="font-mono text-xs text-slate-500 hover:underline">
                  {cr.reqKey}
                </Link>
                <span className="ml-2 text-slate-800">{cr.description}</span>
                <p className="text-xs text-slate-500">
                  Reason: {cr.reason ?? "—"} · requested by {cr.requestedBy ?? "?"}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Deadline changes (last 14 days)">
        {deadlineChanges.length === 0 ? (
          <Empty>None.</Empty>
        ) : (
          <ul className="space-y-1 text-sm">
            {deadlineChanges.map((a, i) => (
              <li key={i}>
                <span className="text-slate-800">{a.summary}</span>
                <span className="ml-2 text-xs text-slate-500">
                  {a.reason ? `Reason: ${a.reason} · ` : ""}
                  {fmtDateTime(a.at)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Overrides (last 14 days)">
        {overrides.length === 0 ? (
          <Empty>None.</Empty>
        ) : (
          <ul className="space-y-1 text-sm">
            {overrides.map((a, i) => (
              <li key={i}>
                <span className="text-slate-800">{a.summary}</span>
                <span className="ml-2 text-xs text-slate-500">
                  {a.reason ? `Reason: ${a.reason} · ` : ""}
                  {fmtDateTime(a.at)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Tasks in progress on unapproved scope">
        {unapproved.length === 0 ? (
          <Empty>None.</Empty>
        ) : (
          <ul className="space-y-1 text-sm">
            {unapproved.map((t) => (
              <li key={t.taskKey}>
                <Link
                  to={`/p/${projectId}/tasks/${t.taskKey}`}
                  className="text-slate-900 hover:underline"
                >
                  <span className="mr-2 font-mono text-xs text-slate-500">{t.taskKey}</span>
                  {t.title}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Unacknowledged reports">
        {unacked.length === 0 ? (
          <Empty>None.</Empty>
        ) : (
          <ul className="space-y-1 text-sm">
            {unacked.map((r) => (
              <li key={r.reportId}>
                <span className="text-slate-800">
                  Report for {fmtDate(r.periodStart)} (published {fmtDateTime(r.publishedAt)})
                </span>
                <span className="ml-2 text-xs text-slate-500">
                  awaiting {(r.awaiting ?? []).length} user
                  {(r.awaiting ?? []).length === 1 ? "" : "s"}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
