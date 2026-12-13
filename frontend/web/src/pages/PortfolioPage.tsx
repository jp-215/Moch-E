import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { RagBadge } from "../components/Badge";
import { btnPrimary, Card, Empty, ErrorNote, FormRow, inputCls, Loading } from "../components/Form";
import { required } from "../lib/errors";
import { humanize } from "../lib/format";

export default function PortfolioPage() {
  const queryClient = useQueryClient();
  const portfolio = useQuery({
    queryKey: ["portfolio"],
    queryFn: async () => {
      const { data } = await api().GET("/pm/portfolio");
      return required(data).projects;
    },
  });

  const [name, setName] = useState("");
  const [key, setKey] = useState("");
  const [timezone, setTimezone] = useState("UTC");

  const createProject = useMutation({
    mutationFn: async () => {
      const { data } = await api().POST("/pm/projects", {
        body: { name, key: key.toUpperCase(), timezone },
      });
      return required(data);
    },
    onSuccess: () => {
      setName("");
      setKey("");
      void queryClient.invalidateQueries({ queryKey: ["portfolio"] });
      void queryClient.invalidateQueries({ queryKey: ["me"] });
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    createProject.mutate();
  }

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold text-slate-900">Portfolio</h1>

      {portfolio.isLoading && <Loading />}
      <ErrorNote error={portfolio.error} />
      {portfolio.data && portfolio.data.length === 0 && (
        <Empty>No projects yet. Create one below.</Empty>
      )}
      {portfolio.data && portfolio.data.length > 0 && (
        <ul className="space-y-2">
          {portfolio.data.map((p) => {
            const counts = p.taskCounts ?? {};
            const total = Object.values(counts).reduce((a, b) => a + b, 0);
            return (
              <li key={p.projectId}>
                <Link
                  to={`/p/${p.projectId}/overview`}
                  className="block rounded-md border border-slate-200 bg-white p-4 hover:border-slate-400"
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="font-medium text-slate-900">{p.name}</span>
                      {p.key && <span className="ml-2 text-xs text-slate-500">{p.key}</span>}
                    </div>
                    <RagBadge rag={p.rag} />
                  </div>
                  <div className="mt-2 flex flex-wrap gap-4 text-xs text-slate-600">
                    <span>{total} tasks</span>
                    <span>{p.openFlags ?? 0} open flags</span>
                    <span>{p.requirementCount ?? 0} requirements</span>
                    {Object.entries(counts).map(([status, n]) => (
                      <span key={status} className="text-slate-400">
                        {humanize(status)}: {n}
                      </span>
                    ))}
                  </div>
                </Link>
              </li>
            );
          })}
        </ul>
      )}

      <Card title="Create project">
        <form onSubmit={submit} className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <FormRow label="Name">
            <input
              className={inputCls}
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </FormRow>
          <FormRow label="Key (2–6 capitals)">
            <input
              className={inputCls}
              value={key}
              onChange={(e) => setKey(e.target.value)}
              pattern="[A-Za-z0-9]{2,6}"
              required
            />
          </FormRow>
          <FormRow label="Timezone">
            <input
              className={inputCls}
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
            />
          </FormRow>
          <div className="flex items-end">
            <button type="submit" className={btnPrimary} disabled={createProject.isPending}>
              {createProject.isPending ? "Creating…" : "Create project"}
            </button>
          </div>
        </form>
        <ErrorNote error={createProject.error} />
      </Card>
    </div>
  );
}
