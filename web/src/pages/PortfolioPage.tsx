import { useQuery } from "@tanstack/react-query";
import { api } from "../api";

export default function PortfolioPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      const result = await api().GET("/me");
      return result.data;
    },
  });

  return (
    <section>
      <h1 className="text-xl font-semibold text-slate-900">Portfolio</h1>
      <p className="mt-1 text-sm text-slate-500">
        Projects with health and rollups arrive in Phase 3.
      </p>
      {isLoading && <p className="mt-4 text-sm text-slate-500">Loading…</p>}
      {error && <p className="mt-4 text-sm text-red-600">{String(error)}</p>}
      {data && (
        <ul className="mt-4 space-y-2">
          {data.projects.length === 0 && (
            <li className="rounded-md border border-dashed border-slate-300 p-4 text-sm text-slate-500">
              No projects yet. Create one from the PM console (Phase 2).
            </li>
          )}
          {data.projects.map((project) => (
            <li key={project.projectId} className="rounded-md border border-slate-200 bg-white p-4">
              <span className="font-medium text-slate-900">{project.name}</span>
              <span className="ml-2 text-xs text-slate-500">{project.projectRole}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
