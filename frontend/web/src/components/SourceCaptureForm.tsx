import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { required } from "../lib/errors";
import { SOURCE_TYPES, type SourceRef, type SourceType } from "../lib/apiTypes";
import { humanize } from "../lib/format";
import { btnPrimary, ErrorNote, FormRow, inputCls } from "./Form";

/** Capture a source of truth (§5.5) — used on the submit, sources and
 * requirement pages. */
export default function SourceCaptureForm({
  projectId,
  onCaptured,
}: {
  projectId: string;
  onCaptured?: (source: SourceRef) => void;
}) {
  const queryClient = useQueryClient();
  const [type, setType] = useState<SourceType>("MEETING_NOTES");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [participants, setParticipants] = useState("");
  const [occurredAt, setOccurredAt] = useState("");

  const capture = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST("/projects/{projectId}/sources", {
        params: { path: { projectId } },
        body: {
          type,
          title,
          content,
          participants: participants
            .split(",")
            .map((p) => p.trim())
            .filter(Boolean),
          ...(occurredAt ? { occurredAt: new Date(occurredAt).toISOString() } : {}),
        },
      });
      return required(data);
    },
    onSuccess: (source) => {
      void queryClient.invalidateQueries({ queryKey: ["project", projectId, "sources"] });
      setTitle("");
      setContent("");
      setParticipants("");
      setOccurredAt("");
      onCaptured?.(source);
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    capture.mutate();
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <FormRow label="Type">
          <select
            className={inputCls}
            value={type}
            onChange={(e) => setType(e.target.value as SourceType)}
          >
            {SOURCE_TYPES.map((t) => (
              <option key={t} value={t}>
                {humanize(t)}
              </option>
            ))}
          </select>
        </FormRow>
        <FormRow label="Occurred at">
          <input
            type="datetime-local"
            className={inputCls}
            value={occurredAt}
            onChange={(e) => setOccurredAt(e.target.value)}
          />
        </FormRow>
      </div>
      <FormRow label="Title">
        <input
          className={inputCls}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          required
        />
      </FormRow>
      <FormRow label="Content">
        <textarea
          className={inputCls}
          rows={4}
          value={content}
          onChange={(e) => setContent(e.target.value)}
          required
        />
      </FormRow>
      <FormRow label="Participants (comma-separated)">
        <input
          className={inputCls}
          value={participants}
          onChange={(e) => setParticipants(e.target.value)}
          placeholder="alice@example.com, bob@example.com"
        />
      </FormRow>
      <button type="submit" className={btnPrimary} disabled={capture.isPending}>
        {capture.isPending ? "Capturing…" : "Capture source"}
      </button>
      <ErrorNote error={capture.error} />
    </form>
  );
}
