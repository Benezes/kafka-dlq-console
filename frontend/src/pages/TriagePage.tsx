import { useEffect, useRef, useState } from "react";
import { ApiError, api, type Coord, type GroupedScan, type HeaderEntry, type InspectedMessage } from "../api";
import { FixGroupDialog } from "../components/FixGroupDialog";
import { FormatBadge } from "../components/FormatBadge";
import { MessageInspector } from "../components/MessageInspector";
import { ReplayPanel } from "../components/ReplayPanel";
import { StatusBanner } from "../components/StatusBanner";
import { payloadKindLabel, statusLabel } from "../status";

type Props = {
  clusterId: number;
  topic: string;
  onOpenLicense: () => void;
};

type Banner = {
  kind: "error" | "notice";
  text: string;
  licenseLink: boolean;
};

export function TriagePage({ clusterId, topic, onOpenLicense }: Props) {
  const [scan, setScan] = useState<GroupedScan | null>(null);
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<InspectedMessage | null>(null);
  const [fixing, setFixing] = useState<GroupedScan["groups"][number] | null>(null);
  const [banner, setBanner] = useState<Banner | null>(null);
  const [checked, setChecked] = useState<Record<string, boolean>>({});
  const inspector = useRef<HTMLElement>(null);

  async function load(nextPage = page) {
    const result = await api.scan(clusterId, topic, nextPage);
    setScan(result);
    setPage(result.page);
  }

  function showBanner(next: Banner) {
    setBanner(next);
  }

  function showError(err: unknown, fallback: string) {
    const apiError = err instanceof ApiError ? err : null;
    const text = err instanceof Error ? err.message : fallback;
    showBanner({
      kind: "error",
      text,
      licenseLink: apiError?.code === "license_limit" || text.includes("Daily replay limit"),
    });
  }

  useEffect(() => {
    load(1).catch((err: Error) => showError(err, "Scan failed"));
  }, [clusterId, topic]);

  useEffect(() => {
    if (!banner || banner.kind === "error") {
      return;
    }
    const timer = window.setTimeout(() => setBanner(null), 6000);
    return () => window.clearTimeout(timer);
  }, [banner]);

  async function openMessage(partition: number, offset: number) {
    setSelected(await api.inspect(clusterId, topic, partition, offset));
  }

  async function jumpToMessage({ partition, offset }: Coord) {
    try {
      await load();
      await openMessage(partition, offset);
      inspector.current?.scrollIntoView?.({ behavior: "smooth" });
    } catch (err) {
      showError(err, "Unable to open message");
    }
  }

  async function saveRepair(message: InspectedMessage, payload: string, headers: HeaderEntry[]) {
    try {
      await api.repair({
        cluster_id: clusterId,
        topic,
        partition: message.partition,
        offset: message.offset,
        repaired_payload: payload,
        repaired_headers: headers,
      });
      showBanner({ kind: "notice", text: "Repair saved", licenseLink: false });
      await load();
      await openMessage(message.partition, message.offset);
    } catch (err) {
      showError(err, "Repair failed");
    }
  }

  async function finishReplay(replayed: Coord[]) {
    const done = new Set(replayed.map((item) => `${item.partition}:${item.offset}`));
    setChecked((current) => Object.fromEntries(Object.entries(current).filter(([key]) => !done.has(key))));
    await load();
  }

  async function finishGroupRepair(text: string) {
    setFixing(null);
    showBanner({ kind: "notice", text, licenseLink: false });
    try {
      await load();
      if (selected) {
        await openMessage(selected.partition, selected.offset);
      }
    } catch (err) {
      showError(err, "Scan failed");
    }
  }

  function selectedItems() {
    return Object.entries(checked)
      .filter(([, value]) => value)
      .map(([key]) => {
        const [partition, offset] = key.split(":");
        return { partition: Number(partition), offset: Number(offset) };
      });
  }

  if (!scan) {
    return <p className="text-sm text-[var(--muted)]">Reading {topic} without committing offsets…</p>;
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[0.95fr_1.05fr]">
      <section className="min-w-0">
        <p className="text-xs uppercase tracking-[0.18em] text-[var(--muted)]">Triage</p>
        <h2 className="mt-1 text-2xl font-semibold">{topic}</h2>
        <p className="mt-2 text-sm text-[var(--muted)]">
          {scan.message_count} messages grouped by exception. Page {scan.page} of {scan.page_count}.
        </p>
        {banner ? (
          <div className="fixed bottom-6 right-6 z-20 w-[min(28rem,calc(100vw-3rem))] rounded-2xl shadow-lg">
            <StatusBanner
              kind={banner.kind}
              text={banner.text}
              actionLabel={banner.licenseLink ? "Open License" : undefined}
              onAction={banner.licenseLink ? onOpenLicense : undefined}
              onDismiss={() => setBanner(null)}
            />
          </div>
        ) : null}
        <div className="mt-6 space-y-4">
          {scan.groups.map((group) => (
            <article key={group.group_key} className="rounded-3xl border border-[var(--line)] bg-[var(--card)] p-5">
              <div className="flex items-baseline justify-between gap-3">
                <h3 className="min-w-0 break-words font-medium">{group.exception_type}</h3>
                <div className="flex shrink-0 items-baseline gap-3 text-sm">
                  <span className="text-[var(--muted)]">{group.count}</span>
                  <button className="underline" type="button" onClick={() => setFixing(group)}>
                    Fix group
                  </button>
                </div>
              </div>
              {group.cause ? <p className="mt-1 break-words text-sm">Caused by {group.cause}</p> : null}
              <p className="mt-1 line-clamp-2 break-words text-sm text-[var(--muted)]" title={group.message}>
                {group.message || group.source}
              </p>
              <ul className="mt-3 space-y-2">
                {group.messages.map((message) => {
                  const key = `${message.partition}:${message.offset}`;
                  const kindLabel = payloadKindLabel(message.payload_kind);
                  return (
                    <li key={key} className="flex items-center justify-between gap-3 text-sm">
                      <label className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={Boolean(checked[key])}
                          onChange={(event) => setChecked((current) => ({ ...current, [key]: event.target.checked }))}
                        />
                        p{message.partition} · offset {message.offset}
                        <span className="text-[var(--muted)]"> · {statusLabel(message.status)}</span>
                        {kindLabel ? <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-900">{kindLabel}</span> : null}
                        <FormatBadge format={message.payload_format} />
                      </label>
                      <button className="underline" type="button" onClick={() => openMessage(message.partition, message.offset)}>
                        Inspect
                      </button>
                    </li>
                  );
                })}
              </ul>
            </article>
          ))}
        </div>
        <div className="mt-4 flex gap-2">
          <button
            className="rounded-full border border-[var(--line)] px-3 py-1 text-sm"
            type="button"
            disabled={scan.page <= 1}
            onClick={() => load(scan.page - 1).catch((err: Error) => showError(err, "Scan failed"))}
          >
            Previous
          </button>
          <button
            className="rounded-full border border-[var(--line)] px-3 py-1 text-sm"
            type="button"
            disabled={scan.page >= scan.page_count}
            onClick={() => load(scan.page + 1).catch((err: Error) => showError(err, "Scan failed"))}
          >
            Next
          </button>
        </div>
        <ReplayPanel
          clusterId={clusterId}
          topic={topic}
          items={selectedItems()}
          onNotice={(text, licenseLink) => showBanner({ kind: "notice", text, licenseLink })}
          onError={showError}
          onReplayed={finishReplay}
          onInspect={jumpToMessage}
        />
      </section>
      <section ref={inspector} className="min-w-0 self-start rounded-3xl border border-[var(--line)] bg-[var(--card)] p-6">
        {selected ? (
          <MessageInspector
            key={`${selected.partition}:${selected.offset}:${selected.repair?.updated_at ?? ""}`}
            message={selected}
            onSave={(payload, headers) => saveRepair(selected, payload, headers)}
          />
        ) : (
          <p className="text-sm text-[var(--muted)]">Select a message to inspect headers, payload, and save a repaired copy.</p>
        )}
      </section>
      {fixing ? (
        <FixGroupDialog
          clusterId={clusterId}
          topic={topic}
          group={fixing}
          onClose={() => setFixing(null)}
          onSaved={finishGroupRepair}
        />
      ) : null}
    </div>
  );
}
