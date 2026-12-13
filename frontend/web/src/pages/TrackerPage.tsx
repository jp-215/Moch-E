import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { Badge, ReqStatusChip } from "../components/Badge";
import {
  btnDanger,
  btnPrimary,
  btnSecondary,
  Empty,
  ErrorNote,
  FormRow,
  inputCls,
  Loading,
} from "../components/Form";
import type { TrackerRow } from "../lib/apiTypes";
import { required } from "../lib/errors";
import { fmtDateTime } from "../lib/format";
import { useProjectId } from "../lib/useProject";

type RowAction = "validate" | "change-request" | null;

export default function TrackerPage() {
  const projectId = useProjectId();
  const tracker = useQuery({
    queryKey: ["tracker", projectId],
    queryFn: async () => {
      const { data } = await api().GET("/business/projects/{projectId}/requirements", {
        params: { path: { projectId } },
      });
      return required(data).requirements;
    },
  });
  const pending = useQuery({
    queryKey: ["pending", projectId],
    queryFn: async () => {
      const { data } = await api().GET("/projects/{projectId}/pending-actions", {
        params: { path: { projectId } },
      });
      return required(data).actions;
    },
  });

  const confirmVerbalKeys = new Set(
    (pending.data ?? [])
      .filter((a) => a.type === "CONFIRM_VERBAL_APPROVAL" && a.reqKey)
      .map((a) => a.reqKey as string),
  );

  if (tracker.isLoading) return <Loading />;
  if (tracker.error) return <ErrorNote error={tracker.error} />;
  const rows = tracker.data ?? [];

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold text-slate-900">Requirement tracker</h1>
      {rows.length === 0 && <Empty>No requirements submitted yet.</Empty>}
      {rows.length > 0 && (
        <div className="overflow-x-auto rounded-md border border-slate-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs text-slate-500">
                <th className="px-3 py-2">Key</th>
                <th className="px-3 py-2">Title</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Waiting on</th>
                <th className="px-3 py-2">Updated</th>
                <th className="px-3 py-2">Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <TrackerRowView
                  key={row.reqKey}
                  projectId={projectId}
                  row={row}
                  needsVerbalConfirm={confirmVerbalKeys.has(row.reqKey)}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function TrackerRowView({
  projectId,
  row,
  needsVerbalConfirm,
}: {
  projectId: string;
  row: TrackerRow;
  needsVerbalConfirm: boolean;
}) {
  const queryClient = useQueryClient();
  const [openForm, setOpenForm] = useState<RowAction>(null);
  const [note, setNote] = useState("");
  const [crDescription, setCrDescription] = useState("");
  const [crReason, setCrReason] = useState("");

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["tracker", projectId] });
    void queryClient.invalidateQueries({ queryKey: ["pending", projectId] });
  };

  const path = { projectId, reqKey: row.reqKey };

  const submit = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST(
        "/business/projects/{projectId}/requirements/{reqKey}/submit",
        { params: { path }, body: { expectedVersion: row.version } },
      );
      return required(data);
    },
    onSuccess: invalidate,
  });

  const withdraw = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST(
        "/business/projects/{projectId}/requirements/{reqKey}/withdraw",
        { params: { path }, body: { expectedVersion: row.version } },
      );
      return required(data);
    },
    onSuccess: invalidate,
  });

  const validate = useMutation({
    mutationFn: async (decision: "approve" | "request_changes") => {
      const { data } = await api().POST(
        "/business/projects/{projectId}/requirements/{reqKey}/validation",
        {
          params: { path },
          body: { decision, note: note || undefined, expectedVersion: row.version },
        },
      );
      return required(data);
    },
    onSuccess: () => {
      setNote("");
      setOpenForm(null);
      invalidate();
    },
  });

  const confirmVerbal = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST(
        "/business/projects/{projectId}/requirements/{reqKey}/confirm-verbal",
        { params: { path } },
      );
      return required(data);
    },
    onSuccess: invalidate,
  });

  const changeRequest = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST(
        "/business/projects/{projectId}/requirements/{reqKey}/change-requests",
        { params: { path }, body: { description: crDescription, reason: crReason } },
      );
      return required(data);
    },
    onSuccess: () => {
      setCrDescription("");
      setCrReason("");
      setOpenForm(null);
      invalidate();
    },
  });

  const mutationError =
    submit.error ?? withdraw.error ?? validate.error ?? confirmVerbal.error ?? changeRequest.error;
  const busy =
    submit.isPending ||
    withdraw.isPending ||
    validate.isPending ||
    confirmVerbal.isPending ||
    changeRequest.isPending;

  const canSubmit = row.status === "DRAFT" && row.mine !== false;
  const canWithdraw = (row.status === "DRAFT" || row.status === "SUBMITTED") && row.mine !== false;
  const canValidate = row.status === "PENDING_VALIDATION";
  const canChangeRequest = ["APPROVED", "IN_DEVELOPMENT", "SHIPPED"].includes(row.status);

  return (
    <>
      <tr className="border-b border-slate-100 align-top">
        <td className="px-3 py-2 font-mono text-xs text-slate-500">{row.reqKey}</td>
        <td className="px-3 py-2 text-slate-900">{row.title}</td>
        <td className="px-3 py-2">
          <div className="flex flex-wrap items-center gap-1">
            <ReqStatusChip status={row.status} />
            {row.changePending && <Badge tone="amber">Change pending</Badge>}
          </div>
        </td>
        <td className="px-3 py-2 text-slate-600">{row.waitingOn}</td>
        <td className="whitespace-nowrap px-3 py-2 text-xs text-slate-500">
          {fmtDateTime(row.updatedAt)}
        </td>
        <td className="px-3 py-2">
          <div className="flex flex-wrap gap-1.5">
            {canSubmit && (
              <button className={btnPrimary} disabled={busy} onClick={() => submit.mutate()}>
                Submit
              </button>
            )}
            {canWithdraw && (
              <button className={btnSecondary} disabled={busy} onClick={() => withdraw.mutate()}>
                Withdraw
              </button>
            )}
            {canValidate && (
              <button
                className={btnPrimary}
                disabled={busy}
                onClick={() => setOpenForm(openForm === "validate" ? null : "validate")}
              >
                Validate…
              </button>
            )}
            {needsVerbalConfirm && (
              <button
                className={btnPrimary}
                disabled={busy}
                onClick={() => confirmVerbal.mutate()}
              >
                Confirm verbal
              </button>
            )}
            {canChangeRequest && (
              <button
                className={btnSecondary}
                disabled={busy}
                onClick={() => setOpenForm(openForm === "change-request" ? null : "change-request")}
              >
                Request change…
              </button>
            )}
          </div>
        </td>
      </tr>
      {(openForm !== null || mutationError) && (
        <tr className="border-b border-slate-100 bg-slate-50">
          <td colSpan={6} className="px-3 py-3">
            {openForm === "validate" && (
              <div className="space-y-2">
                <FormRow label="Note (required when requesting changes)">
                  <input
                    className={inputCls}
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                  />
                </FormRow>
                <div className="flex gap-2">
                  <button
                    className={btnPrimary}
                    disabled={busy}
                    onClick={() => validate.mutate("approve")}
                  >
                    Approve
                  </button>
                  <button
                    className={btnDanger}
                    disabled={busy || !note.trim()}
                    onClick={() => validate.mutate("request_changes")}
                  >
                    Request changes
                  </button>
                </div>
              </div>
            )}
            {openForm === "change-request" && (
              <form
                className="space-y-2"
                onSubmit={(e: FormEvent) => {
                  e.preventDefault();
                  changeRequest.mutate();
                }}
              >
                <FormRow label="What should change?">
                  <textarea
                    className={inputCls}
                    rows={2}
                    value={crDescription}
                    onChange={(e) => setCrDescription(e.target.value)}
                    required
                  />
                </FormRow>
                <FormRow label="Reason">
                  <input
                    className={inputCls}
                    value={crReason}
                    onChange={(e) => setCrReason(e.target.value)}
                    required
                  />
                </FormRow>
                <button type="submit" className={btnPrimary} disabled={busy}>
                  File change request
                </button>
              </form>
            )}
            <ErrorNote error={mutationError} />
          </td>
        </tr>
      )}
    </>
  );
}
