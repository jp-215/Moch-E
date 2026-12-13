import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { Empty, ErrorNote, inputCls, Loading } from "../components/Form";
import { required } from "../lib/errors";
import { fmtDateTime } from "../lib/format";
import { useProjectId } from "../lib/useProject";

export default function AuditPage() {
  const projectId = useProjectId();
  const [entityType, setEntityType] = useState("");
  const [entityId, setEntityId] = useState("");
  const [type, setType] = useState("");

  const activities = useQuery({
    queryKey: ["activities", projectId, entityType, entityId, type],
    queryFn: async () => {
      const { data } = await api().GET("/projects/{projectId}/activities", {
        params: {
          path: { projectId },
          query: {
            ...(entityType && entityId ? { entityType, entityId } : {}),
            ...(type ? { type } : {}),
            limit: 100,
          },
        },
      });
      return required(data).activities;
    },
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold text-slate-900">Audit log</h1>
      <div className="flex flex-wrap gap-3">
        <select
          aria-label="Entity type"
          className={`${inputCls} w-auto`}
          value={entityType}
          onChange={(e) => setEntityType(e.target.value)}
        >
          <option value="">Any entity type</option>
          <option value="TASK">Task</option>
          <option value="REQUIREMENT">Requirement</option>
          <option value="PROJECT">Project</option>
          <option value="REPORT">Report</option>
          <option value="SOURCE">Source</option>
        </select>
        <input
          aria-label="Entity id"
          className={`${inputCls} w-44`}
          placeholder="Entity id (e.g. CP2-12)"
          value={entityId}
          onChange={(e) => setEntityId(e.target.value)}
        />
        <input
          aria-label="Activity type"
          className={`${inputCls} w-56`}
          placeholder="Activity type (e.g. task.status_changed)"
          value={type}
          onChange={(e) => setType(e.target.value)}
        />
      </div>
      {entityType && !entityId && (
        <p className="text-xs text-slate-500">
          Give an entity id as well to filter by entity.
        </p>
      )}

      {activities.isLoading && <Loading />}
      <ErrorNote error={activities.error} />
      {activities.data && activities.data.length === 0 && <Empty>No activities.</Empty>}
      {activities.data && activities.data.length > 0 && (
        <div className="overflow-x-auto rounded-md border border-slate-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs text-slate-500">
                <th className="px-3 py-2">Time</th>
                <th className="px-3 py-2">Type</th>
                <th className="px-3 py-2">Actor role</th>
                <th className="px-3 py-2">Summary</th>
                <th className="px-3 py-2">Reason</th>
              </tr>
            </thead>
            <tbody>
              {activities.data.map((a, i) => {
                const actor = (a.actor ?? {}) as Record<string, unknown>;
                return (
                  <tr key={i} className="border-b border-slate-100 align-top">
                    <td className="whitespace-nowrap px-3 py-2 text-xs text-slate-500">
                      {fmtDateTime(a.createdAt)}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2 font-mono text-xs text-slate-600">
                      {a.type}
                    </td>
                    <td className="px-3 py-2 text-xs text-slate-600">
                      {String(actor["role"] ?? actor["actorType"] ?? "—")}
                    </td>
                    <td className="px-3 py-2 text-slate-800">{a.summary}</td>
                    <td className="px-3 py-2 text-xs text-slate-500">{a.reason ?? "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
