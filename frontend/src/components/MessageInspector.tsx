import { useState } from "react";
import type { HeaderEntry, InspectedMessage } from "../api";
import { toHeaderEntries, toHeaderRows } from "../headers";
import { payloadKindLabel, statusLabel } from "../status";
import { FormatBadge } from "./FormatBadge";
import { HeaderEditor } from "./HeaderEditor";
import { INK_BUTTON } from "./styles";

type Props = {
  message: InspectedMessage;
  onSave: (payload: string, headers: HeaderEntry[]) => Promise<void>;
};

function originLabel({ exception }: InspectedMessage): string {
  if (!exception.original_topic) {
    return "unknown";
  }
  const partition = exception.original_partition === null ? "" : ` [partition ${exception.original_partition}]`;
  const offset = exception.original_offset === null ? "" : ` · offset ${exception.original_offset}`;
  return `${exception.original_topic}${partition}${offset}`;
}

export function MessageInspector({ message, onSave }: Props) {
  const [payload, setPayload] = useState(message.working_payload);
  const [headers, setHeaders] = useState(() => toHeaderRows(message.working_headers));
  const kindLabel = payloadKindLabel(message.payload_kind);

  return (
    <>
      <p className="text-xs uppercase tracking-[0.18em] text-[var(--muted)]">
        Partition {message.partition} · offset {message.offset}
      </p>
      <h2 className="mt-1 break-words text-xl font-semibold">{message.exception.exception_type}</h2>
      <p className="mt-2 break-words text-sm text-[var(--muted)]">{message.exception.message}</p>
      <p className="mt-4 text-sm">Original topic: {originLabel(message)}</p>
      <p className="mt-2 break-all text-sm">
        Key: <code className="text-xs">{message.key ?? "none"}</code>
      </p>
      <p className="mt-2 text-sm text-[var(--muted)]">Status: {statusLabel(message.status)}</p>
      {kindLabel ? (
        <p className="mt-3 rounded-2xl bg-amber-100 px-3 py-2 text-sm text-amber-950">
          Warning: original payload is a {kindLabel}. Repair it before replay.
        </p>
      ) : null}
      {message.editable ? null : (
        <p className="mt-3 flex flex-wrap items-center gap-2 text-sm">
          <FormatBadge format={message.payload_format} />
          <span>binary: replay as-is only</span>
          <span className="text-[var(--muted)]">{message.payload_bytes} bytes</span>
        </p>
      )}
      <label className="mt-5 block text-sm">
        Payload
        <textarea
          className="mt-1 h-56 w-full rounded-2xl border border-[var(--line)] bg-white p-3 font-mono text-xs disabled:bg-[var(--bg)]"
          value={payload}
          disabled={!message.editable}
          onChange={(event) => setPayload(event.target.value)}
        />
      </label>
      <HeaderEditor rows={headers} readOnly={!message.editable} onChange={setHeaders} />
      {message.editable ? (
        <>
          <p className="mt-3 text-xs text-[var(--muted)]">
            The original Kafka message stays unchanged. Repair stores a working copy.
          </p>
          <button className={`${INK_BUTTON} mt-4`} type="button" onClick={() => onSave(payload, toHeaderEntries(headers))}>
            Save repair
          </button>
        </>
      ) : null}
    </>
  );
}
