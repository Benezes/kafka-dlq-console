import type { PayloadFormat } from "../api";
import { payloadFormatLabel } from "../status";

export function FormatBadge({ format }: { format: PayloadFormat }) {
  const label = payloadFormatLabel(format);
  if (!label) {
    return null;
  }
  return (
    <span className="whitespace-nowrap rounded-full border border-[var(--line)] bg-white px-2 py-0.5 text-xs text-[var(--accent)]">
      {label}
    </span>
  );
}
