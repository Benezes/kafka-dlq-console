import { useState, type FormEvent } from "react";

type Props = {
  onSubmit: (username: string, password: string) => Promise<void>;
};

export function LoginPage({ onSubmit }: Props) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await onSubmit(username, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to sign in");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center px-6">
      <form onSubmit={handleSubmit} className="w-full max-w-md rounded-3xl border border-[var(--line)] bg-[var(--card)] p-8">
        <p className="text-xs uppercase tracking-[0.18em] text-[var(--muted)]">Kafka dead letters</p>
        <h1 className="mt-2 text-3xl font-semibold">Sign in</h1>
        <p className="mt-2 text-sm text-[var(--muted)]">Triage, repair, and replay failed messages without leaving your VPC.</p>
        <label className="mt-8 block text-sm">
          Username
          <input
            className="mt-1 w-full rounded-xl border border-[var(--line)] bg-white px-3 py-2"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            autoComplete="username"
          />
        </label>
        <label className="mt-4 block text-sm">
          Password
          <input
            className="mt-1 w-full rounded-xl border border-[var(--line)] bg-white px-3 py-2"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
          />
        </label>
        {error ? <p className="mt-4 text-sm text-red-700">{error}</p> : null}
        <button
          className="mt-6 w-full rounded-full bg-[var(--accent)] px-4 py-2.5 text-white disabled:opacity-60"
          disabled={busy}
          type="submit"
        >
          Continue
        </button>
      </form>
    </div>
  );
}
