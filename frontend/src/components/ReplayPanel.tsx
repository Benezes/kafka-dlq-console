import { useEffect, useState } from "react";
import { api, type Coord, type ReplayBatch, type ReplayPreviewItem, type ReplayRequest, type ReplayResult } from "../api";
import { RecentReplays } from "./RecentReplays";
import { ReplayPlanList } from "./ReplayPlanList";
import { ACCENT_BUTTON, FIELD, INK_BUTTON, OUTLINE_BUTTON } from "./styles";

type Props = {
  clusterId: number;
  topic: string;
  items: Coord[];
  onNotice: (text: string, licenseLink: boolean) => void;
  onError: (error: unknown, fallback: string) => void;
  onReplayed: (replayed: Coord[]) => Promise<void>;
  onInspect: (coord: Coord) => void;
};

type Plan = { signature: string; items: ReplayPreviewItem[] };

function replaySummary(result: ReplayResult, selectedCount: number): string {
  const parts = [`Replayed ${result.replayed}`];
  if (result.failed) {
    parts.push(`failed ${result.failed}`);
  }
  if (result.skipped) {
    parts.push(`skipped ${result.skipped}`);
  }
  const summary = parts.join(", ");
  return result.canary ? `${summary}. Verify it, then replay the remaining ${selectedCount - result.replayed}.` : summary;
}

export function ReplayPanel({ clusterId, topic, items, onNotice, onError, onReplayed, onInspect }: Props) {
  const [force, setForce] = useState(false);
  const [forceReason, setForceReason] = useState("");
  const [keepHeaders, setKeepHeaders] = useState(false);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [batches, setBatches] = useState<ReplayBatch[]>([]);
  const [busy, setBusy] = useState(false);
  const request: ReplayRequest = {
    cluster_id: clusterId,
    topic,
    items,
    force,
    force_reason: forceReason,
    keep_dlq_headers: keepHeaders,
  };
  const signature = JSON.stringify(request);
  const several = items.length > 1;
  const disabled = busy || !items.length;

  useEffect(() => {
    let active = true;
    api
      .replayBatches(clusterId, topic)
      .then((result) => active && setBatches(result))
      .catch(() => active && setBatches([]));
    return () => {
      active = false;
    };
  }, [clusterId, topic]);

  async function run(action: () => Promise<void>, fallback: string) {
    setBusy(true);
    try {
      await action();
    } catch (err) {
      onError(err, fallback);
    } finally {
      setBusy(false);
    }
  }

  function preview() {
    return run(async () => {
      const result = await api.previewReplay(request);
      setPlan({ signature, items: result.items });
      onNotice(
        `${result.allowed} allowed, ${result.blocked} blocked`,
        result.items.some((item) => item.reason === "daily_limit_exceeded"),
      );
    }, "Preview failed");
  }

  function replay(canary: boolean) {
    return run(async () => {
      const result = await api.executeReplay({ ...request, canary });
      setPlan(null);
      onNotice(replaySummary(result, items.length), false);
      await onReplayed(result.items.filter((item) => item.status === "success"));
      setBatches(await api.replayBatches(clusterId, topic));
    }, "Replay failed");
  }

  return (
    <div className="mt-6 rounded-3xl border border-[var(--line)] bg-[var(--card)] p-5">
      <h3 className="font-medium">Replay selected</h3>
      <p className="mt-1 text-sm text-[var(--muted)]">
        Preview first. Already replayed offsets and keys with newer state stay blocked unless you force them.
      </p>
      <label className="mt-3 flex items-center gap-2 text-sm">
        <input type="checkbox" checked={keepHeaders} onChange={(event) => setKeepHeaders(event.target.checked)} />
        Keep DLQ headers
      </label>
      <label className="mt-2 flex items-center gap-2 text-sm">
        <input type="checkbox" checked={force} onChange={(event) => setForce(event.target.checked)} />
        Force duplicates and newer state
      </label>
      {force ? (
        <input
          aria-label="Force reason"
          className={`${FIELD} mt-2 w-full`}
          placeholder="Reason required"
          value={forceReason}
          onChange={(event) => setForceReason(event.target.value)}
        />
      ) : null}
      <div className="mt-4 flex flex-wrap gap-2">
        <button className={OUTLINE_BUTTON} type="button" disabled={disabled} onClick={preview}>
          Dry-run
        </button>
        {several ? (
          <button className={ACCENT_BUTTON} type="button" disabled={disabled} onClick={() => replay(true)}>
            Replay 1 first
          </button>
        ) : null}
        <button className={several ? INK_BUTTON : ACCENT_BUTTON} type="button" disabled={disabled} onClick={() => replay(false)}>
          {several ? `Replay all ${items.length}` : "Replay"}
        </button>
      </div>
      <ReplayPlanList items={plan?.signature === signature ? plan.items : []} />
      <RecentReplays batches={batches} onInspect={onInspect} onError={onError} />
    </div>
  );
}
