import { Navigate } from "react-router-dom";
import { Empty, ErrorNote, Loading } from "../components/Form";
import { useMe } from "../lib/useProject";

/** Business users land on the epic status of their first project. */
export default function BusinessLanding() {
  const me = useMe();
  if (me.isLoading) return <Loading />;
  if (me.error) return <ErrorNote error={me.error} />;
  const first = me.data?.projects[0];
  if (!first) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold text-slate-900">Epic status</h1>
        <Empty>You are not a member of any project yet. Ask your PM for an invitation.</Empty>
      </div>
    );
  }
  return <Navigate to={`/p/${first.projectId}/epic-status`} replace />;
}
