import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { Badge } from "../components/Badge";
import {
  btnPrimary,
  btnSecondary,
  Card,
  Empty,
  ErrorNote,
  FormRow,
  inputCls,
  Loading,
} from "../components/Form";
import ReportSections from "../components/ReportSections";
import type { Report, ReportContent } from "../lib/apiTypes";
import { required } from "../lib/errors";
import { fmtDate, fmtDateTime } from "../lib/format";
import { useProjectId } from "../lib/useProject";

export default function ReportsPage() {
  const projectId = useProjectId();
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const reports = useQuery({
    queryKey: ["reports", projectId],
    queryFn: async () => {
      const { data } = await api().GET("/pm/projects/{projectId}/reports", {
        params: { path: { projectId } },
      });
      return required(data).reports;
    },
  });

  const draftNow = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST("/pm/projects/{projectId}/reports", {
        params: { path: { projectId } },
      });
      return required(data);
    },
    onSuccess: (report) => {
      setSelectedId(report.reportId);
      void queryClient.invalidateQueries({ queryKey: ["reports", projectId] });
    },
  });

  if (reports.isLoading) return <Loading />;
  if (reports.error) return <ErrorNote error={reports.error} />;
  const list = reports.data ?? [];
  const drafts = list.filter((r) => r.status === "DRAFT");
  const published = list.filter((r) => r.status !== "DRAFT");
  const selected = list.find((r) => r.reportId === selectedId) ?? null;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-slate-900">Reports</h1>
        <button className={btnPrimary} disabled={draftNow.isPending} onClick={() => draftNow.mutate()}>
          {draftNow.isPending ? "Drafting…" : "Draft report now"}
        </button>
      </div>
      <ErrorNote error={draftNow.error} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Drafts">
          {drafts.length === 0 ? (
            <Empty>No drafts.</Empty>
          ) : (
            <ReportList reports={drafts} selectedId={selectedId} onSelect={setSelectedId} />
          )}
        </Card>
        <Card title="Published">
          {published.length === 0 ? (
            <Empty>Nothing published yet.</Empty>
          ) : (
            <ReportList reports={published} selectedId={selectedId} onSelect={setSelectedId} />
          )}
        </Card>
      </div>

      {selected && (
        <ReportView
          key={`${selected.reportId}:${selected.version ?? 0}`}
          projectId={projectId}
          report={selected}
        />
      )}
    </div>
  );
}

function ReportList({
  reports,
  selectedId,
  onSelect,
}: {
  reports: Report[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  return (
    <ul className="space-y-1">
      {reports.map((r) => (
        <li key={r.reportId}>
          <button
            onClick={() => onSelect(r.reportId)}
            className={`flex w-full items-center justify-between rounded-md border px-3 py-2 text-left text-sm ${
              r.reportId === selectedId
                ? "border-slate-900 bg-slate-50"
                : "border-slate-200 bg-white hover:border-slate-400"
            }`}
          >
            <span className="text-slate-900">
              {r.type ?? "Report"} · {fmtDate(r.periodStart)} – {fmtDate(r.periodEnd)}
            </span>
            <span className="flex items-center gap-2 text-xs text-slate-500">
              {r.publishedAt && <span>published {fmtDateTime(r.publishedAt)}</span>}
              <Badge tone={r.status === "DRAFT" ? "amber" : "green"}>{r.status}</Badge>
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

function ReportView({ projectId, report }: { projectId: string; report: Report }) {
  const queryClient = useQueryClient();
  const isDraft = report.status === "DRAFT";
  const [editing, setEditing] = useState(false);
  const [raw, setRaw] = useState(() => JSON.stringify(report.content ?? {}, null, 2));
  const [parseError, setParseError] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: async (content: ReportContent) => {
      const { data } = await api().PATCH("/pm/projects/{projectId}/reports/{reportId}", {
        params: { path: { projectId, reportId: report.reportId } },
        body: { content, expectedVersion: report.version ?? 1 },
      });
      return required(data);
    },
    onSuccess: () => {
      setEditing(false);
      void queryClient.invalidateQueries({ queryKey: ["reports", projectId] });
    },
  });

  const publish = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST("/pm/projects/{projectId}/reports/{reportId}/publish", {
        params: { path: { projectId, reportId: report.reportId } },
        body: { expectedVersion: report.version ?? 1 },
      });
      return required(data);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["reports", projectId] });
    },
  });

  function saveRaw() {
    try {
      const parsed = JSON.parse(raw) as ReportContent;
      setParseError(null);
      save.mutate(parsed);
    } catch (err) {
      setParseError(`Invalid JSON: ${String(err)}`);
    }
  }

  return (
    <Card
      title={`${report.type ?? "Report"} · ${fmtDate(report.periodStart)} – ${fmtDate(report.periodEnd)} (${report.status})`}
    >
      <ReportSections content={report.content} />

      {isDraft && (
        <div className="mt-4 border-t border-slate-100 pt-4">
          {!editing ? (
            <div className="flex gap-2">
              <button className={btnSecondary} onClick={() => setEditing(true)}>
                Edit content (JSON)
              </button>
              <button
                className={btnPrimary}
                disabled={publish.isPending}
                onClick={() => publish.mutate()}
              >
                {publish.isPending ? "Publishing…" : "Publish"}
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              <FormRow label="Content (raw JSON — section arrays: shipped, inProgress, yetToShip, blocked, atRisk, deadlineChanges, requirementChanges, decisions, asks)">
                <textarea
                  className={`${inputCls} font-mono text-xs`}
                  rows={16}
                  value={raw}
                  onChange={(e) => setRaw(e.target.value)}
                />
              </FormRow>
              {parseError && <p className="text-sm text-red-600">{parseError}</p>}
              <div className="flex gap-2">
                <button className={btnPrimary} disabled={save.isPending} onClick={saveRaw}>
                  {save.isPending ? "Saving…" : "Save draft"}
                </button>
                <button className={btnSecondary} onClick={() => setEditing(false)}>
                  Cancel
                </button>
              </div>
            </div>
          )}
          <ErrorNote error={save.error} />
          <ErrorNote error={publish.error} />
        </div>
      )}
    </Card>
  );
}
