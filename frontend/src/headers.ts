import type { HeaderEntry } from "./api";
import { nextId } from "./ids";

export type HeaderRow = HeaderEntry & { id: string };

export function toHeaderRows(headers: HeaderEntry[]): HeaderRow[] {
  return headers.map((header) => ({ ...header, id: nextId() }));
}

export function toHeaderEntries(rows: HeaderRow[]): HeaderEntry[] {
  return rows.map(({ name, value, encoding }) => ({ name, value, encoding }));
}
