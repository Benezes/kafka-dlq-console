import { useEffect, useState } from "react";
import { api } from "../api";
import { auditReason, blockReasonLabel } from "../status";

export function AuditPage() {
  const [events, setEvents] = useState<
    Array<{
      id: number;
      actor: string;
      action: string;
      status: string;
      dlq_topic: string;
      offset: number | null;
      target_topic: string;
      detail: Record<string, unknown>;
      created_at: string;
    }>
  >([]);

  useEffect(() => {
    api.audit().then(setEvents).catch(() => setEvents([]));
  }, []);

  return (
    <section>
      <h2 className="text-2xl font-semibold">Audit log</h2>
      <p className="mt-2 text-sm text-[var(--muted)]">Every triage, repair, and replay action is recorded here.</p>
      <div className="mt-6 overflow-hidden rounded-3xl border border-[var(--line)] bg-[var(--card)]">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[var(--line)] text-[var(--muted)]">
            <tr>
              <th className="px-4 py-3 font-medium">When</th>
              <th className="px-4 py-3 font-medium">Actor</th>
              <th className="px-4 py-3 font-medium">Action</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3 font-medium">Source</th>
              <th className="px-4 py-3 font-medium">Reason</th>
            </tr>
          </thead>
          <tbody>
            {events.map((event) => (
              <tr key={event.id} className="border-b border-[var(--line)] last:border-0">
                <td className="px-4 py-3">{new Date(event.created_at).toLocaleString()}</td>
                <td className="px-4 py-3">{event.actor}</td>
                <td className="px-4 py-3">{event.action}</td>
                <td className="px-4 py-3">{event.status}</td>
                <td className="px-4 py-3">
                  {event.dlq_topic}
                  {event.offset !== null ? ` @ ${event.offset}` : ""}
                  {event.target_topic ? ` → ${event.target_topic}` : ""}
                </td>
                <td className="px-4 py-3">{event.status === "success" ? "" : blockReasonLabel(auditReason(event.detail), event.detail?.newer_offset)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
