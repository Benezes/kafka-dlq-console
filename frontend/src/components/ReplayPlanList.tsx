import type { ReplayPreviewItem } from "../api";
import { blockReasonLabel, replayNotes, routingLabel } from "../status";

function ReplayPlanRow({ item }: { item: ReplayPreviewItem }) {
  return (
    <li className="py-2.5">
      <div className="flex items-baseline justify-between gap-3">
        <span>
          p{item.partition} · offset {item.offset} <span className="font-medium">{routingLabel(item)}</span>
        </span>
        <span className={item.allowed ? "text-[var(--accent)]" : "text-right text-red-700"}>
          {item.allowed ? "allowed" : blockReasonLabel(item.reason, item.newer_offset)}
        </span>
      </div>
      {replayNotes(item).map((note) => (
        <p key={note} className="mt-0.5 text-xs text-amber-900">
          {note}
        </p>
      ))}
      {item.headers_removed.length ? (
        <details className="mt-0.5 text-xs text-[var(--muted)]">
          <summary className="cursor-pointer" title={item.headers_removed.join("\n")}>
            headers removed ({item.headers_removed.length})
          </summary>
          <p className="mt-1 break-words font-mono">{item.headers_removed.join(", ")}</p>
        </details>
      ) : null}
    </li>
  );
}

export function ReplayPlanList({ items }: { items: ReplayPreviewItem[] }) {
  if (!items.length) {
    return null;
  }
  return (
    <ul aria-label="Dry-run result" className="mt-4 max-h-96 divide-y divide-[var(--line)] overflow-y-auto text-sm">
      {items.map((item) => (
        <ReplayPlanRow key={`${item.partition}:${item.offset}`} item={item} />
      ))}
    </ul>
  );
}
