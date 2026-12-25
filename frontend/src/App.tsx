import { useEffect, useState } from "react";
import { api, type LicenseStatus } from "./api";
import { Shell } from "./components/Shell";
import { AuditPage } from "./pages/AuditPage";
import { ClustersPage } from "./pages/ClustersPage";
import { LicensePage } from "./pages/LicensePage";
import { LoginPage } from "./pages/LoginPage";
import { TriagePage } from "./pages/TriagePage";

type Route =
  | { name: "clusters" }
  | { name: "triage"; clusterId?: number; topic?: string }
  | { name: "audit" }
  | { name: "license" };

export default function App() {
  const [username, setUsername] = useState<string | null>(null);
  const [license, setLicense] = useState<LicenseStatus | null>(null);
  const [route, setRoute] = useState<Route>({ name: "clusters" });
  const [lastTriage, setLastTriage] = useState<{ clusterId: number; topic: string } | null>(null);
  const [ready, setReady] = useState(false);

  function openTriage(clusterId: number, topic: string) {
    setLastTriage({ clusterId, topic });
    setRoute({ name: "triage", clusterId, topic });
  }

  useEffect(() => {
    api
      .csrf()
      .then(() => api.me())
      .then(async (me) => {
        setUsername(me.username);
        setLicense(await api.license());
      })
      .catch(() => setUsername(null))
      .finally(() => setReady(true));
  }, []);

  if (!ready) {
    return <div className="flex min-h-screen items-center justify-center text-sm text-[var(--muted)]">Loading…</div>;
  }

  if (!username) {
    return (
      <LoginPage
        onSubmit={async (user, password) => {
          await api.csrf();
          const me = await api.login(user, password);
          setUsername(me.username);
          setLicense(await api.license());
        }}
      />
    );
  }

  return (
    <Shell
      username={username}
      plan={license?.plan || "community"}
      route={route.name}
      onNavigate={(next) => {
        if (next === "audit") {
          setRoute({ name: "audit" });
        } else if (next === "license") {
          setRoute({ name: "license" });
        } else if (next === "clusters") {
          setRoute({ name: "clusters" });
        } else if (next === "triage") {
          setRoute((current) => {
            if (current.name === "triage" && current.clusterId !== undefined && current.topic) {
              return current;
            }
            return lastTriage ? { name: "triage", ...lastTriage } : { name: "triage" };
          });
        }
      }}
      onLogout={async () => {
        await api.logout();
        setUsername(null);
      }}
    >
      {route.name === "clusters" ? (
        <ClustersPage onOpenTriage={openTriage} />
      ) : null}
      {route.name === "triage" && route.clusterId !== undefined && route.topic ? (
        <TriagePage
          clusterId={route.clusterId}
          topic={route.topic}
          onOpenLicense={() => setRoute({ name: "license" })}
        />
      ) : null}
      {route.name === "triage" && (route.clusterId === undefined || !route.topic) ? (
        <section>
          <h2 className="text-2xl font-semibold">Triage</h2>
          <p className="mt-2 text-sm text-[var(--muted)]">Open a DLQ topic from Clusters.</p>
          <button
            className="mt-4 rounded-full border border-[var(--line)] px-4 py-2 text-sm"
            type="button"
            onClick={() => setRoute({ name: "clusters" })}
          >
            Open Clusters
          </button>
        </section>
      ) : null}
      {route.name === "audit" ? <AuditPage /> : null}
      {route.name === "license" ? <LicensePage /> : null}
    </Shell>
  );
}
