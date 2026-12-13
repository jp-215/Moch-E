export default function MyTasksPage() {
  return (
    <section>
      <h1 className="text-xl font-semibold text-slate-900">My tasks</h1>
      <p className="mt-1 text-sm text-slate-500">
        Your assigned tasks with requirements and acceptance criteria arrive in Phase 3.
      </p>
      <div className="mt-4 rounded-md border border-dashed border-slate-300 p-4 text-sm text-slate-500">
        Nothing assigned yet.
      </div>
    </section>
  );
}
