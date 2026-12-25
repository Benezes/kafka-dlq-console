type Props = {
  kind: "error" | "notice";
  text: string;
  actionLabel?: string;
  onAction?: () => void;
  onDismiss: () => void;
};

export function StatusBanner({ kind, text, actionLabel, onAction, onDismiss }: Props) {
  const tone = kind === "error" ? "border-red-200 bg-red-50 text-red-800" : "border-[var(--line)] bg-white text-[var(--accent)]";
  return (
    <div className={`mt-4 flex items-start justify-between gap-4 rounded-2xl border px-4 py-3 text-sm ${tone}`} role="status">
      <div>
        <p>{text}</p>
        {actionLabel && onAction ? (
          <button className="mt-2 underline" type="button" onClick={onAction}>
            {actionLabel}
          </button>
        ) : null}
      </div>
      <button className="text-xs uppercase tracking-[0.14em]" type="button" onClick={onDismiss}>
        Dismiss
      </button>
    </div>
  );
}
