import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { Badge } from "../components/Badge";
import { btnPrimary, Card, Empty, ErrorNote, FormRow, inputCls, Loading } from "../components/Form";
import ReportSections from "../components/ReportSections";
import type { Report } from "../lib/apiTypes";
import { required } from "../lib/errors";
import { fmtDate, fmtDateTime } from "../lib/format";
import { useProjectId } from "../lib/useProject";

export default function BizReportsPage() {
  const projectId = useProjectId();
  const reports = useQuery({
    queryKey: ["biz-reports", projectId],
    queryFn: async () => {
      const { data } = await api().GET("/business/projects/{projectId}/reports", {
        params: { path: { projectId } },
      });
      return required(data).reports;
    },
  });

  if (reports.isLoading) return <Loading />;
  if (reports.error) return <ErrorNote error={reports.error} />;
  const list = reports.data ?? [];

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold text-slate-900">Reports</h1>
      {list.length === 0 && <Empty>No reports published yet.</Empty>}
      {list.map((report) => (
        <ReportCard key={report.reportId} projectId={projectId} report={report} />
      ))}
    </div>
  );
}

function ReportCard({ projectId, report }: { projectId: string; report: Report }) {
  const queryClient = useQueryClient();
  const [comment, setComment] = useState("");
  const acknowledge = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST(
        "/business/projects/{projectId}/reports/{reportId}/acknowledge",
        {
          params: { path: { projectId, reportId: report.reportId } },
          body: comment ? { comment } : {},
        },
      );
      return required(data);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["biz-reports", projectId] });
      void queryClient.invalidateQueries({ queryKey: ["pending", projectId] });
    },
  });

  return (
    <Card
      title={`${report.type ?? "Report"} · ${fmtDate(report.periodStart)} – ${fmtDate(report.periodEnd)}`}
    >
      <div className="mb-3 flex items-center gap-2 text-xs text-slate-500">
        {report.publishedAt && <span>Published {fmtDateTime(report.publishedAt)}</span>}
        {report.acknowledgedByMe ? (
          <Badge tone="green">Acknowledged</Badge>
        ) : (
          <Badge tone="amber">Awaiting your acknowledgement</Badge>
        )}
      </div>
      <ReportSections content={report.content} />
      {!report.acknowledgedByMe && (
        <div className="mt-4 space-y-2 border-t border-slate-100 pt-3">
          <FormRow label="Comment (optional)">
            <input
              className={inputCls}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />
          </FormRow>
          <button
            className={btnPrimary}
            disabled={acknowledge.isPending}
            onClick={() => acknowledge.mutate()}
          >
            {acknowledge.isPending ? "Acknowledging…" : "Acknowledge"}
          </button>
          <ErrorNote error={acknowledge.error} />
        </div>
      )}
    </Card>
  );
}
