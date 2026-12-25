import { useEffect, useState, type FormEvent } from "react";
import { api, type Cluster } from "../api";

type Props = {
  onOpenTriage: (clusterId: number, topic: string) => void;
};

export function ClustersPage({ onOpenTriage }: Props) {
  const [clusters, setClusters] = useState<Cluster[]>([]);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [topics, setTopics] = useState<Record<number, string[]>>({});
  const [dlq, setDlq] = useState<Record<number, Array<{ name: string }>>>({});

  async function refresh() {
    const list = await api.clusters();
    setClusters(list);
    const nextTopics: Record<number, string[]> = {};
    const nextDlq: Record<number, Array<{ name: string }>> = {};
    await Promise.all(
      list.map(async (cluster) => {
        nextDlq[cluster.id] = await api.dlqTopics(cluster.id);
        try {
          nextTopics[cluster.id] = (await api.topics(cluster.id)).topics;
        } catch {
          nextTopics[cluster.id] = [];
        }
      }),
    );
    setTopics(nextTopics);
    setDlq(nextDlq);
  }

  useEffect(() => {
    refresh().catch((err: Error) => setError(err.message));
  }, []);

  async function saveStripHeaders(event: FormEvent<HTMLFormElement>, cluster: Cluster) {
    event.preventDefault();
    const patterns = String(new FormData(event.currentTarget).get("strip_headers") || "")
      .split(",")
      .map((pattern) => pattern.trim())
      .filter(Boolean);
    setError("");
    try {
      const saved = await api.updateStripHeaders(cluster.id, patterns);
      setClusters((current) => current.map((item) => (item.id === saved.id ? saved : item)));
      setStatus(`${cluster.name}: headers to strip saved`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to save headers");
    }
  }

  async function createCluster(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setError("");
    try {
      await api.createCluster({
        name: String(form.get("name") || ""),
        bootstrap_servers: String(form.get("bootstrap_servers") || ""),
        security_protocol: String(form.get("security_protocol") || "PLAINTEXT"),
        sasl_mechanism: String(form.get("sasl_mechanism") || ""),
        username: String(form.get("username") || ""),
        password: String(form.get("password") || ""),
      });
      formElement.reset();
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to save cluster");
    }
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[1.1fr_0.9fr]">
      <section>
        <h2 className="text-2xl font-semibold">Clusters</h2>
        <p className="mt-2 max-w-xl text-sm text-[var(--muted)]">
          Connect a Kafka, MSK, or Redpanda cluster. Credentials stay encrypted and never appear again after save.
        </p>
        {error ? <p className="mt-4 text-sm text-red-700">{error}</p> : null}
        {status ? <p className="mt-4 text-sm text-[var(--accent)]">{status}</p> : null}
        <div className="mt-6 space-y-4">
          {clusters.map((cluster) => (
            <article key={cluster.id} className="rounded-3xl border border-[var(--line)] bg-[var(--card)] p-5">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <h3 className="text-lg font-medium">{cluster.name}</h3>
                  <p className="text-sm text-[var(--muted)]">
                    {cluster.bootstrap_servers} · {cluster.security_protocol}
                  </p>
                </div>
                <button
                  className="rounded-full border border-[var(--line)] px-3 py-1 text-sm"
                  type="button"
                  onClick={async () => {
                    try {
                      const result = await api.testCluster(cluster.id);
                      setStatus(`${cluster.name}: ${result.broker_count} broker(s) reachable`);
                    } catch (err) {
                      setError(err instanceof Error ? err.message : "Connection failed");
                    }
                  }}
                >
                  Test connection
                </button>
              </div>
              <form
                className="mt-4 flex gap-2"
                onSubmit={async (event) => {
                  event.preventDefault();
                  const form = new FormData(event.currentTarget);
                  const name = String(form.get("topic") || "");
                  await api.addDlqTopic(cluster.id, name);
                  await refresh();
                }}
              >
                <input
                  name="topic"
                  list={`topics-${cluster.id}`}
                  placeholder="orders.DLT"
                  className="flex-1 rounded-xl border border-[var(--line)] bg-white px-3 py-2 text-sm"
                />
                <datalist id={`topics-${cluster.id}`}>
                  {(topics[cluster.id] || []).map((topic) => (
                    <option key={topic} value={topic} />
                  ))}
                </datalist>
                <button className="rounded-full bg-[var(--ink)] px-3 py-2 text-sm text-white" type="submit">
                  Add DLQ
                </button>
              </form>
              <ul className="mt-3 space-y-2">
                {(dlq[cluster.id] || []).map((topic) => (
                  <li key={topic.name} className="flex items-center justify-between text-sm">
                    <span>{topic.name}</span>
                    <button
                      className="text-[var(--accent)] underline"
                      type="button"
                      onClick={() => onOpenTriage(cluster.id, topic.name)}
                    >
                      Open triage
                    </button>
                  </li>
                ))}
              </ul>
              <details className="mt-3 text-sm">
                <summary className="cursor-pointer text-[var(--muted)]">
                  Extra headers to strip on replay ({cluster.strip_headers.length})
                </summary>
                <form className="mt-2 flex gap-2" onSubmit={(event) => saveStripHeaders(event, cluster)}>
                  <input
                    name="strip_headers"
                    aria-label={`Extra headers to strip for ${cluster.name}`}
                    defaultValue={cluster.strip_headers.join(", ")}
                    placeholder="traceparent, retry_topic-*"
                    className="flex-1 rounded-xl border border-[var(--line)] bg-white px-3 py-2 text-sm"
                  />
                  <button className="rounded-full border border-[var(--line)] px-3 py-2 text-sm" type="submit">
                    Save
                  </button>
                </form>
              </details>
            </article>
          ))}
        </div>
      </section>
      <section className="rounded-3xl border border-[var(--line)] bg-[var(--card)] p-6">
        <h2 className="text-xl font-semibold">Add a cluster</h2>
        <form className="mt-5 space-y-3" onSubmit={createCluster}>
          <input name="name" required placeholder="Production MSK" className="w-full rounded-xl border border-[var(--line)] px-3 py-2" />
          <input
            name="bootstrap_servers"
            required
            placeholder="broker:9092"
            className="w-full rounded-xl border border-[var(--line)] px-3 py-2"
          />
          <select name="security_protocol" className="w-full rounded-xl border border-[var(--line)] px-3 py-2">
            <option>PLAINTEXT</option>
            <option>SASL_PLAINTEXT</option>
            <option>SASL_SSL</option>
            <option>SSL</option>
          </select>
          <select name="sasl_mechanism" className="w-full rounded-xl border border-[var(--line)] px-3 py-2">
            <option value="">No SASL</option>
            <option>PLAIN</option>
            <option>SCRAM-SHA-256</option>
            <option>SCRAM-SHA-512</option>
          </select>
          <input name="username" placeholder="Username" className="w-full rounded-xl border border-[var(--line)] px-3 py-2" />
          <input name="password" type="password" placeholder="Password" className="w-full rounded-xl border border-[var(--line)] px-3 py-2" />
          <button className="w-full rounded-full bg-[var(--accent)] px-4 py-2.5 text-white" type="submit">
            Save cluster
          </button>
        </form>
      </section>
    </div>
  );
}
