import { toHeaderRows, type HeaderRow } from "../headers";
import { FIELD } from "./styles";

type Props = {
  rows: HeaderRow[];
  readOnly: boolean;
  onChange: (rows: HeaderRow[]) => void;
};

function BinaryValue({ row }: { row: HeaderRow }) {
  return (
    <code className="min-w-0 flex-1 break-all rounded-xl bg-[var(--bg)] px-3 py-2 text-xs">
      {row.encoding === "hex" ? `0x${row.value}` : "null"}
      {typeof row.decoded === "number" ? <span className="text-[var(--muted)]"> = {row.decoded}</span> : null}
    </code>
  );
}

export function HeaderEditor({ rows, readOnly, onChange }: Props) {
  function update(id: string, change: Partial<HeaderRow>) {
    onChange(rows.map((row) => (row.id === id ? { ...row, ...change } : row)));
  }

  return (
    <fieldset className="mt-4 text-sm">
      <legend>Headers ({rows.length})</legend>
      <ul className="mt-1 max-h-72 space-y-1.5 overflow-y-auto">
        {rows.map((row) => (
          <li key={row.id} className="flex items-start gap-1.5">
            <input
              aria-label="Header name"
              className={`${FIELD} w-1/2 font-mono text-xs`}
              title={row.name}
              value={row.name}
              readOnly={readOnly}
              onChange={(event) => update(row.id, { name: event.target.value })}
            />
            {row.encoding === "text" ? (
              <textarea
                aria-label={`Value of ${row.name}`}
                className={`${FIELD} min-w-0 flex-1 resize-y font-mono text-xs`}
                rows={1}
                value={row.value}
                readOnly={readOnly}
                onChange={(event) => update(row.id, { value: event.target.value })}
              />
            ) : (
              <BinaryValue row={row} />
            )}
            {readOnly ? null : (
              <button
                aria-label={`Remove ${row.name}`}
                className="px-1.5 py-2 text-[var(--muted)]"
                type="button"
                onClick={() => onChange(rows.filter((item) => item.id !== row.id))}
              >
                ×
              </button>
            )}
          </li>
        ))}
      </ul>
      {readOnly ? null : (
        <button
          className="mt-2 text-xs underline"
          type="button"
          onClick={() => onChange([...rows, ...toHeaderRows([{ name: "", value: "", encoding: "text" }])])}
        >
          Add header
        </button>
      )}
    </fieldset>
  );
}
