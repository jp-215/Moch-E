import type { ReportContent } from "../lib/apiTypes";

export const REPORT_SECTIONS: { key: keyof ReportContent & string; label: string }[] = [
  { key: "shipped", label: "Shipped" },
  { key: "inProgress", label: "In progress" },
  { key: "yetToShip", label: "Yet to ship" },
  { key: "blocked", label: "Blocked" },
  { key: "atRisk", label: "At risk" },
  { key: "deadlineChanges", label: "Deadline changes" },
  { key: "requirementChanges", label: "Requirement changes" },
  { key: "decisions", label: "Decisions" },
  { key: "asks", label: "Asks for the business" },
];

/** Best-effort readable line for a structured report row. */
function itemLine(item: unknown): string {
  if (item === null || item === undefined) return "";
  if (typeof item !== "object") return String(item);
  const record = item as Record<string, unknown>;
  const parts: string[] = [];
  for (const [key, value] of Object.entries(record)) {
    if (value === null || value === undefined || value === "") continue;
    if (typeof value === "object") {
      if (Array.isArray(value) && value.length > 0) {
        parts.push(`${key}: ${value.map((v) => itemLine(v)).join("; ")}`);
      }
      continue;
    }
    parts.push(`${key}: ${String(value)}`);
  }
  return parts.join(" · ");
}

export default function ReportSections({ content }: { content?: ReportContent }) {
  if (!content) return <p className="text-sm text-slate-500">No content.</p>;
  return (
    <div className="space-y-4">
      {REPORT_SECTIONS.map(({ key, label }) => {
        const raw = content[key];
        const items = Array.isArray(raw) ? raw : [];
        return (
          <section key={key}>
            <h3 className="text-xs font-semibold uppercase text-slate-500">{label}</h3>
            {items.length === 0 ? (
              <p className="mt-1 text-sm text-slate-400">Nothing.</p>
            ) : (
              <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-700">
                {items.map((item, i) => (
                  <li key={i}>{itemLine(item)}</li>
                ))}
              </ul>
            )}
          </section>
        );
      })}
    </div>
  );
}
