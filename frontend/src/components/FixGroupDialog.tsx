import { useEffect, useMemo, useRef, useState } from "react";
import { api, type GroupRepairPreview, type GroupedScan, type RepairOperation } from "../api";
import {
  CAST_LABELS,
  MAX_OPERATIONS,
  OPERATION_LABELS,
  changeOperation,
  newDraft,
  toOperations,
  type OperationDraft,
} from "../repairOperations";
import { repairReasonLabel } from "../status";
import { ACCENT_BUTTON, FIELD, OUTLINE_BUTTON } from "./styles";

const PREVIEW_DELAY_MS = 350;

type Props = {
  clusterId: number;
  topic: string;
  group: GroupedScan["groups"][number];
  onClose: () => void;
  onSaved: (text: string) => void;
};

type OperationResult = { operations: RepairOperation[]; error: string };
type PreviewState = { signature: string; preview: GroupRepairPreview | null; error: string };

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}

function readOperations(drafts: OperationDraft[]): OperationResult {
  try {
    return { operations: toOperations(drafts), error: "" };
  } catch (err) {
    return { operations: [], error: errorText(err, "Invalid value") };
  }
}

function OperationValue({ draft, onChange }: { draft: OperationDraft; onChange: (value: string) => void }) {
  if (draft.op === "remove") {
    return null;
  }
  if (draft.op === "cast") {
    return (
      <select aria-label="Cast to" className={`${FIELD} flex-1`} value={draft.value} onChange={(event) => onChange(event.target.value)}>
        {Object.entries(CAST_LABELS).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
    );
  }
  const label = draft.op === "rename" ? "New name" : "New value";
  return (
    <input
      aria-label={label}
      className={`${FIELD} min-w-0 flex-1`}
      placeholder={draft.op === "rename" ? "new_name" : 'PENDING, 49.9 or "49.9"'}
      value={draft.value}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

function describeReasons(preview: GroupRepairPreview): string {
  return preview.invalid_reasons.map(({ reason, count }) => `${count} ${repairReasonLabel(reason)}`).join(", ");
}

function PreviewResult({ preview }: { preview: GroupRepairPreview }) {
  return (
    <div>
      <output className="text-sm font-medium">
        {preview.affected} affected · {preview.valid} valid · {preview.invalid} invalid
      </output>
      {preview.examined < preview.group_count ? (
        <p className="mt-1 text-xs text-amber-900">
          Covers the first {preview.examined} of {preview.group_count} messages.
        </p>
      ) : null}
      {preview.invalid_reasons.length ? (
        <p className="mt-1 text-xs text-[var(--muted)]">
          Left unchanged: {describeReasons(preview)}
        </p>
      ) : null}
      {preview.samples.map((sample) => (
        <div key={`${sample.partition}:${sample.offset}`} className="mt-3">
          <p className="text-xs text-[var(--muted)]">
            p{sample.partition} · offset {sample.offset}
          </p>
          <div className="mt-1 grid gap-2 sm:grid-cols-2">
            <pre aria-label="Before" className="max-h-48 overflow-auto rounded-2xl bg-[var(--bg)] p-3 text-xs">{sample.before}</pre>
            <pre aria-label="After" className="max-h-48 overflow-auto rounded-2xl border border-[var(--accent)] bg-white p-3 text-xs">
              {sample.after}
            </pre>
          </div>
        </div>
      ))}
    </div>
  );
}

export function FixGroupDialog({ clusterId, topic, group, onClose, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [drafts, setDrafts] = useState<OperationDraft[]>(() => [newDraft()]);
  const [state, setState] = useState<PreviewState>({ signature: "", preview: null, error: "" });
  const [saving, setSaving] = useState(false);
  const { operations, error: inputError } = useMemo(() => readOperations(drafts), [drafts]);
  const signature = operations.length ? JSON.stringify(operations) : "";
  const current = Boolean(signature) && state.signature === signature;
  const error = inputError || (current ? state.error : "");
  const preview = current ? state.preview : null;

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  useEffect(() => {
    if (!signature) {
      return;
    }
    let active = true;
    const timer = window.setTimeout(async () => {
      let next: PreviewState;
      try {
        const result = await api.previewGroupRepair({
          cluster_id: clusterId,
          topic,
          group_key: group.group_key,
          operations: JSON.parse(signature),
        });
        next = { signature, preview: result, error: "" };
      } catch (err) {
        next = { signature, preview: null, error: errorText(err, "Preview failed") };
      }
      if (active) {
        setState(next);
      }
    }, PREVIEW_DELAY_MS);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [clusterId, topic, group.group_key, signature]);

  function update(id: string, change: (draft: OperationDraft) => OperationDraft) {
    setDrafts((items) => items.map((item) => (item.id === id ? change(item) : item)));
  }

  async function save(items: GroupRepairPreview["items"]) {
    setSaving(true);
    try {
      const result = await api.repairGroup({ cluster_id: clusterId, topic, group_key: group.group_key, operations, items });
      const skipped = result.unchanged + result.invalid;
      onSaved(`Repaired ${result.repaired}${skipped ? `, left ${skipped} unchanged` : ""}. Not replayed yet.`);
    } catch (err) {
      setState({ signature, preview, error: errorText(err, "Repair failed") });
      setSaving(false);
    }
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby="fix-group-title"
      className="m-auto w-full max-w-2xl rounded-3xl border border-[var(--line)] bg-[var(--card)] p-6 text-[var(--ink)] backdrop:bg-black/30"
      onClose={onClose}
    >
      <h2 id="fix-group-title" className="text-xl font-semibold">
        Fix group
      </h2>
      <p className="mt-1 break-words text-sm text-[var(--muted)]">
        {group.cause || group.exception_type} · {group.count} messages. Original Kafka messages stay unchanged.
      </p>
      <ul className="mt-4 space-y-2">
        {drafts.map((draft) => (
          <li key={draft.id} className="flex items-center gap-2">
            <select
              aria-label="Operation"
              className={FIELD}
              value={draft.op}
              onChange={(event) => update(draft.id, (item) => changeOperation(item, event.target.value as OperationDraft["op"]))}
            >
              {Object.entries(OPERATION_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            <input
              aria-label="Field"
              className={`${FIELD} min-w-0 flex-1 font-mono`}
              placeholder="order.amount"
              value={draft.path}
              onChange={(event) => update(draft.id, (item) => ({ ...item, path: event.target.value }))}
            />
            <OperationValue draft={draft} onChange={(value) => update(draft.id, (item) => ({ ...item, value }))} />
            {drafts.length > 1 ? (
              <button
                aria-label="Remove step"
                className="px-1.5 text-[var(--muted)]"
                type="button"
                onClick={() => setDrafts((items) => items.filter((item) => item.id !== draft.id))}
              >
                ×
              </button>
            ) : null}
          </li>
        ))}
      </ul>
      {drafts.length < MAX_OPERATIONS ? (
        <button className="mt-2 text-xs underline" type="button" onClick={() => setDrafts((items) => [...items, newDraft()])}>
          Add step
        </button>
      ) : null}
      <div className="mt-5 min-h-16 border-t border-[var(--line)] pt-4" aria-live="polite">
        {error ? <p className="text-sm text-red-700">{error}</p> : null}
        {preview ? <PreviewResult preview={preview} /> : null}
        {signature && !current ? <p className="text-sm text-[var(--muted)]">Checking the group…</p> : null}
        {!signature && !error ? <p className="text-sm text-[var(--muted)]">Enter a field to see the result before saving.</p> : null}
      </div>
      <div className="mt-5 flex justify-end gap-2">
        <button className={OUTLINE_BUTTON} type="button" onClick={() => dialog.current?.close()}>
          Cancel
        </button>
        <button
          className={ACCENT_BUTTON}
          type="button"
          disabled={saving || !preview?.affected}
          onClick={() => preview && save(preview.items)}
        >
          {preview?.affected ? `Save ${preview.affected} ${preview.affected === 1 ? "repair" : "repairs"}` : "Save repairs"}
        </button>
      </div>
    </dialog>
  );
}
