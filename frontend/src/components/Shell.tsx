import type { ReactNode } from "react";

type Props = {
  username: string;
  plan: string;
  route: string;
  onNavigate: (route: string) => void;
  onLogout: () => void;
  children: ReactNode;
};

const LINKS = [
  { id: "clusters", label: "Clusters" },
  { id: "triage", label: "Triage" },
  { id: "audit", label: "Audit" },
  { id: "license", label: "License" },
];

export function Shell({ username, plan, route, onNavigate, onLogout, children }: Props) {
  return (
    <div className="min-h-screen">
      <header className="border-b border-[var(--line)] bg-[var(--card)]">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div>
            <p className="text-xs uppercase tracking-[0.18em] text-[var(--muted)]">Self-hosted</p>
            <h1 className="text-xl font-semibold">DLQ Console</h1>
          </div>
          <nav className="flex items-center gap-1">
            {LINKS.map((link) => (
              <button
                key={link.id}
                className={`rounded-full px-3 py-1.5 text-sm ${
                  route.startsWith(link.id) ? "bg-[var(--ink)] text-white" : "text-[var(--muted)]"
                }`}
                onClick={() => onNavigate(link.id)}
                type="button"
              >
                {link.label}
              </button>
            ))}
          </nav>
          <div className="flex items-center gap-3 text-sm text-[var(--muted)]">
            <span>
              {username} · {plan}
            </span>
            <button className="underline" onClick={onLogout} type="button">
              Sign out
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-10">{children}</main>
    </div>
  );
}
