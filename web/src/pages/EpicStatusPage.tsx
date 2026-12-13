export default function EpicStatusPage() {
  return (
    <section>
      <h1 className="text-xl font-semibold text-slate-900">Epic status</h1>
      <p className="mt-1 text-sm text-slate-500">
        Shipped, in-progress and yet-to-ship requirements per epic arrive in Phase 5.
      </p>
      <div className="mt-4 rounded-md border border-dashed border-slate-300 p-4 text-sm text-slate-500">
        No epics to show yet.
      </div>
    </section>
  );
}
