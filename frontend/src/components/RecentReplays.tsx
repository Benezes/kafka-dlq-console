import { useState } from "react";
import { api, type Coord, type ReplayBatch, type ReplayVerification } from "../api";
import { verificationLine } from "../status";

type Props = {
  batches: ReplayBatch[];
  onInspect: (coord: Coord) => void;
  onError: (error: unknown, fallback: string) => void;
};

export function RecentReplays({ batches, onInspect, onError }: Props) {
  const [results, setResults] = useState<Record<string, ReplayVerification>>({});
  const [verifying, setVerifying] = useState("");

  async function verify(batchId: string) {
    setVerifying(batchId);
    try {
      const result = await api.verifyReplay(batchId);
      setResults((current) => ({ ...current, [batchId]: result }));
    } catch (err) {
      onError(err, "Verification failed");
    } finally {
      setVerifying("");
    }
  }

  if (!batches.length) {
    return null;
  }

  return (
    <div className="mt-5 border-t border-[var(--line)] pt-4">
      <h4 className="text-sm font-medium">Recent replays</h4>
      <ul className="mt-2 space-y-3 text-sm">
        {batches.map((batch) => {
          const result = results[batch.id];
          return (
            <li key={batch.id}>
              <div className="flex items-center justify-between gap-3">
                <span className="text-[var(--muted)]">
                  {new Date(batch.created_at).toLocaleTimeString()} · {batch.canary ? "first message" : `${batch.replayed} replayed`}
                  {batch.failed ? ` · ${batch.failed} failed` : ""}
                </span>
                <button className="underline disabled:opacity-40" type="button" disabled={Boolean(verifying)} onClick={() => verify(batch.id)}>
                  {verifying === batch.id ? "Verifying…" : "Verify replay"}
                </button>
              </div>
              {result ? (
                <div className="mt-1">
                  <output className="font-medium">{verificationLine(result)}</output>
                  <div className="flex max-h-24 flex-wrap gap-x-3 overflow-y-auto">
                    {result.returned_items.map((item) => (
                      <button
                        key={`${item.partition}:${item.offset}`}
                        className="text-[var(--accent)] underline"
                        type="button"
                        onClick={() => onInspect(item)}
                      >
                        Inspect p{item.partition} · offset {item.offset}
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
