import { useEffect, useState, type FormEvent } from "react";
import { api, type LicenseStatus } from "../api";

export function LicensePage() {
  const [status, setStatus] = useState<LicenseStatus | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.license().then(setStatus).catch((err: Error) => setError(err.message));
  }, []);

  async function install(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const next = await api.installLicense(String(form.get("license_key") || ""));
      setStatus(next);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "License rejected");
    }
  }

  if (!status) {
    return <p className="text-sm text-[var(--muted)]">Loading license…</p>;
  }

  return (
    <section className="max-w-2xl">
      <h2 className="text-2xl font-semibold">License</h2>
      <p className="mt-2 text-sm text-[var(--muted)]">
        Verification is offline. Community mode needs no key: 1 cluster, 1 DLQ topic, 50 replays per day.
      </p>
      <dl className="mt-6 grid grid-cols-2 gap-4 rounded-3xl border border-[var(--line)] bg-[var(--card)] p-6 text-sm">
        <div>
          <dt className="text-[var(--muted)]">Plan</dt>
          <dd className="mt-1 text-lg font-medium">{status.plan}</dd>
        </div>
        <div>
          <dt className="text-[var(--muted)]">Replays today</dt>
          <dd className="mt-1 text-lg font-medium">
            {status.replays_used_today} / {status.max_replays_per_day}
          </dd>
        </div>
        <div>
          <dt className="text-[var(--muted)]">Clusters</dt>
          <dd className="mt-1">{status.max_clusters}</dd>
        </div>
        <div>
          <dt className="text-[var(--muted)]">Active DLQ topics</dt>
          <dd className="mt-1">{status.max_active_dlq_topics}</dd>
        </div>
      </dl>
      <form className="mt-6 space-y-3" onSubmit={install}>
        <textarea
          name="license_key"
          className="h-28 w-full rounded-2xl border border-[var(--line)] bg-white p-3 font-mono text-xs"
          placeholder="Paste a signed license key"
        />
        <button className="rounded-full bg-[var(--accent)] px-4 py-2 text-sm text-white" type="submit">
          Install license
        </button>
      </form>
      {error ? <p className="mt-3 text-sm text-red-700">{error}</p> : null}
    </section>
  );
}
