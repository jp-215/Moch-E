import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { btnPrimary, Card, ErrorNote, FormRow, inputCls } from "../components/Form";
import SourceCaptureForm from "../components/SourceCaptureForm";
import { PRIORITIES, type Requirement, type SourceRef } from "../lib/apiTypes";
import { required } from "../lib/errors";
import { humanize } from "../lib/format";
import { useProjectId, useSources } from "../lib/useProject";

/** Two steps on one page (§6.2): capture the evidence, then the requirement. */
export default function SubmitRequirementPage() {
  const projectId = useProjectId();
  const queryClient = useQueryClient();
  const sources = useSources(projectId);

  const [captured, setCaptured] = useState<SourceRef | null>(null);
  const [sourceId, setSourceId] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState("MEDIUM");
  const [submitNow, setSubmitNow] = useState(true);
  const [created, setCreated] = useState<Requirement | null>(null);

  const chosenSourceId = sourceId || captured?.sourceId || "";

  const create = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST("/business/projects/{projectId}/requirements", {
        params: { path: { projectId } },
        body: {
          title,
          description,
          proposedPriority: priority,
          sourceIds: [chosenSourceId],
          submit: submitNow,
        },
      });
      return required(data);
    },
    onSuccess: (req) => {
      setCreated(req);
      setTitle("");
      setDescription("");
      void queryClient.invalidateQueries({ queryKey: ["tracker", projectId] });
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    create.mutate();
  }

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold text-slate-900">Submit a requirement</h1>
      <p className="text-sm text-slate-600">
        Every requirement needs a source of truth (§5.5): first capture where it came from, then
        describe what you need.
      </p>

      <Card title="Step 1 — capture the source">
        {captured ? (
          <p className="text-sm text-green-700">
            Captured “{captured.title}” ({humanize(captured.type)}). It is selected below — or
            capture another.
          </p>
        ) : null}
        <div className={captured ? "mt-3" : ""}>
          <SourceCaptureForm projectId={projectId} onCaptured={setCaptured} />
        </div>
      </Card>

      <Card title="Step 2 — the requirement">
        <form onSubmit={submit} className="space-y-3">
          <FormRow label="Source">
            <select
              className={inputCls}
              value={chosenSourceId}
              onChange={(e) => setSourceId(e.target.value)}
              required
            >
              <option value="">Choose a source…</option>
              {(sources.data ?? []).map((s) => (
                <option key={s.sourceId} value={s.sourceId}>
                  {humanize(s.type)} — {s.title}
                </option>
              ))}
            </select>
          </FormRow>
          <FormRow label="Title">
            <input
              className={inputCls}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
            />
          </FormRow>
          <FormRow label="Description — what you need and why">
            <textarea
              className={inputCls}
              rows={4}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              required
            />
          </FormRow>
          <FormRow label="Proposed priority">
            <select
              className={inputCls}
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
            >
              {PRIORITIES.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </FormRow>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={submitNow}
              onChange={(e) => setSubmitNow(e.target.checked)}
            />
            Submit to the PM straight away (otherwise it stays a draft)
          </label>
          <button
            type="submit"
            className={btnPrimary}
            disabled={create.isPending || !chosenSourceId}
          >
            {create.isPending ? "Creating…" : submitNow ? "Submit requirement" : "Save draft"}
          </button>
          <ErrorNote error={create.error} />
        </form>
        {created && (
          <p className="mt-3 text-sm text-green-700">
            {created.reqKey} created ({humanize(created.status)}).{" "}
            <Link to={`/p/${projectId}/tracker`} className="underline">
              Follow it in the tracker.
            </Link>
          </p>
        )}
      </Card>
    </div>
  );
}
