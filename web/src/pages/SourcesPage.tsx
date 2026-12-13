import { Badge } from "../components/Badge";
import { Card, Empty, ErrorNote, Loading } from "../components/Form";
import SourceCaptureForm from "../components/SourceCaptureForm";
import { fmtDateTime, humanize } from "../lib/format";
import { useProjectId, useSources } from "../lib/useProject";

export default function SourcesPage() {
  const projectId = useProjectId();
  const sources = useSources(projectId);

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold text-slate-900">Sources of truth</h1>
      <p className="text-sm text-slate-600">
        Evidence behind requirements and validations (§5.5): meeting notes, emails, chat excerpts,
        board snapshots, document notes and verbal validations.
      </p>

      <Card title="Captured sources">
        {sources.isLoading && <Loading />}
        <ErrorNote error={sources.error} />
        {sources.data && sources.data.length === 0 && <Empty>No sources captured yet.</Empty>}
        {sources.data && sources.data.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs text-slate-500">
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Title</th>
                  <th className="py-2 pr-3">Occurred</th>
                  <th className="py-2">Captured by</th>
                </tr>
              </thead>
              <tbody>
                {sources.data.map((s) => (
                  <tr key={s.sourceId} className="border-b border-slate-100">
                    <td className="py-2 pr-3">
                      <Badge tone="slate">{humanize(s.type)}</Badge>
                    </td>
                    <td className="py-2 pr-3 text-slate-900">{s.title}</td>
                    <td className="py-2 pr-3 text-slate-600">{fmtDateTime(s.occurredAt)}</td>
                    <td className="py-2 text-xs text-slate-500">{s.capturedBy ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card title="Capture a source">
        <SourceCaptureForm projectId={projectId} />
      </Card>
    </div>
  );
}
