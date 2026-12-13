import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { FlagBadge, TaskStatusChip } from "../components/Badge";
import { Empty, ErrorNote, Loading } from "../components/Form";
import { TASK_STATUSES, type Task } from "../lib/apiTypes";
import { required } from "../lib/errors";
import { fmtDate, humanize } from "../lib/format";

export default function MyTasksPage() {
  const tasks = useQuery({
    queryKey: ["my-tasks"],
    queryFn: async () => {
      const { data } = await api().GET("/dev/tasks");
      return required(data).tasks;
    },
  });

  const byStatus = new Map<string, Task[]>();
  for (const task of tasks.data ?? []) {
    const list = byStatus.get(task.status) ?? [];
    list.push(task);
    byStatus.set(task.status, list);
  }

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold text-slate-900">My tasks</h1>
      {tasks.isLoading && <Loading />}
      <ErrorNote error={tasks.error} />
      {tasks.data && tasks.data.length === 0 && <Empty>Nothing assigned to you yet.</Empty>}
      {TASK_STATUSES.filter((s) => byStatus.has(s)).map((status) => (
        <section key={status}>
          <h2 className="mb-2 text-sm font-semibold text-slate-700">{humanize(status)}</h2>
          <ul className="space-y-2">
            {(byStatus.get(status) ?? []).map((task) => {
              const flags = (task as Record<string, unknown>).flags;
              return (
                <li key={task.taskKey}>
                  <Link
                    to={`/p/${task.projectId ?? ""}/tasks/${task.taskKey}`}
                    className="flex items-center justify-between gap-3 rounded-md border border-slate-200 bg-white p-3 hover:border-slate-400"
                  >
                    <div className="flex items-center gap-3">
                      <span className="font-mono text-xs text-slate-500">{task.taskKey}</span>
                      <span className="text-sm text-slate-900">{task.title}</span>
                      {Array.isArray(flags) &&
                        flags.map((f) => <FlagBadge key={String(f)} flag={String(f)} />)}
                    </div>
                    <div className="flex items-center gap-3 text-xs text-slate-500">
                      <span>Due {fmtDate(task.dueDate)}</span>
                      <TaskStatusChip status={task.status} />
                    </div>
                  </Link>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </div>
  );
}
