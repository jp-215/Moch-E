import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { Badge } from "../components/Badge";
import { btnPrimary, btnSecondary, Empty, ErrorNote, Loading } from "../components/Form";
import type { PendingAction } from "../lib/apiTypes";
import { required } from "../lib/errors";
import { fmtDate, humanize } from "../lib/format";
import { useProjectId } from "../lib/useProject";

export default function PendingActionsPage() {
  const projectId = useProjectId();
  const pending = useQuery({
    queryKey: ["pending", projectId],
    queryFn: async () => {
      const { data } = await api().GET("/projects/{projectId}/pending-actions", {
        params: { path: { projectId } },
      });
      return required(data).actions;
    },
  });

  if (pending.isLoading) return <Loading />;
  if (pending.error) return <ErrorNote error={pending.error} />;
  const actions = pending.data ?? [];

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold text-slate-900">Pending actions</h1>
      {actions.length === 0 && <Empty>Nothing waiting on you. All caught up.</Empty>}
      <ul className="space-y-2">
        {actions.map((action, i) => (
          <ActionRow key={i} projectId={projectId} action={action} />
        ))}
      </ul>
    </div>
  );
}

function ActionRow({ projectId, action }: { projectId: string; action: PendingAction }) {
  const queryClient = useQueryClient();
  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["pending", projectId] });
    void queryClient.invalidateQueries({ queryKey: ["tracker", projectId] });
    void queryClient.invalidateQueries({ queryKey: ["biz-reports", projectId] });
  };

  const confirmVerbal = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST(
        "/business/projects/{projectId}/requirements/{reqKey}/confirm-verbal",
        { params: { path: { projectId, reqKey: action.reqKey ?? "" } } },
      );
      return required(data);
    },
    onSuccess: invalidate,
  });

  const acknowledge = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST(
        "/business/projects/{projectId}/reports/{reportId}/acknowledge",
        { params: { path: { projectId, reportId: action.reportId ?? "" } }, body: {} },
      );
      return required(data);
    },
    onSuccess: invalidate,
  });

  let label: string;
  let detail: string;
  let control: ReactNode;

  switch (action.type) {
    case "VALIDATE_REQUIREMENT":
      label = "Validation to give";
      detail = `${action.reqKey ?? ""} — ${action.title ?? ""}`;
      control = (
        <Link to={`/p/${projectId}/tracker`} className={btnPrimary}>
          Review in tracker
        </Link>
      );
      break;
    case "CONFIRM_VERBAL_APPROVAL":
      label = "Verbal approval to confirm";
      detail = `${action.reqKey ?? ""} — ${action.title ?? ""}`;
      control = (
        <button
          className={btnPrimary}
          disabled={confirmVerbal.isPending}
          onClick={() => confirmVerbal.mutate()}
        >
          {confirmVerbal.isPending ? "Confirming…" : "Confirm"}
        </button>
      );
      break;
    case "ACKNOWLEDGE_REPORT":
      label = "Report to acknowledge";
      detail = `Report for ${fmtDate(action.periodStart)}`;
      control = (
        <div className="flex gap-2">
          <Link to={`/p/${projectId}/biz-reports`} className={btnSecondary}>
            Read
          </Link>
          <button
            className={btnPrimary}
            disabled={acknowledge.isPending}
            onClick={() => acknowledge.mutate()}
          >
            {acknowledge.isPending ? "Acknowledging…" : "Acknowledge"}
          </button>
        </div>
      );
      break;
    case "REVIEW_REQUIREMENT":
      label = "Requirement to review";
      detail = `${action.reqKey ?? ""} — ${action.title ?? ""}`;
      control = (
        <Link to={`/p/${projectId}/requirements/${action.reqKey ?? ""}`} className={btnPrimary}>
          Review
        </Link>
      );
      break;
    default:
      label = humanize(action.type);
      detail = action.title ?? action.reqKey ?? action.reportId ?? "";
      control = null;
  }

  return (
    <li className="flex items-center justify-between gap-3 rounded-md border border-slate-200 bg-white p-3">
      <div>
        <Badge tone="blue">{label}</Badge>
        <span className="ml-3 text-sm text-slate-800">{detail}</span>
        <ErrorNote error={confirmVerbal.error ?? acknowledge.error} />
      </div>
      {control}
    </li>
  );
}
