import type { RepairOperation } from "./api";
import { nextId } from "./ids";

export type OperationDraft = {
  id: string;
  op: RepairOperation["op"];
  path: string;
  value: string;
};

export const OPERATION_LABELS: Record<RepairOperation["op"], string> = {
  cast: "Cast",
  set: "Set",
  rename: "Rename",
  remove: "Remove",
};

export const CAST_LABELS: Record<string, string> = {
  number: "number",
  integer: "integer",
  string: "string",
  boolean: "boolean",
  uppercase: "UPPERCASE",
  lowercase: "lowercase",
};

export const MAX_OPERATIONS = 10;

export function newDraft(): OperationDraft {
  return { id: nextId(), op: "cast", path: "", value: "number" };
}

export function changeOperation(draft: OperationDraft, op: OperationDraft["op"]): OperationDraft {
  return { ...draft, op, value: op === "cast" ? "number" : "" };
}

function rejectUnsafeInteger(_key: string, value: unknown): unknown {
  if (typeof value === "number" && Number.isInteger(value) && !Number.isSafeInteger(value)) {
    throw new RangeError("Integer is too large. Quote it to store it as text.");
  }
  return value;
}

export function parseSetValue(text: string): unknown {
  try {
    return JSON.parse(text, rejectUnsafeInteger);
  } catch (err) {
    if (err instanceof RangeError) {
      throw err;
    }
    return text;
  }
}

function isComplete(draft: OperationDraft): boolean {
  return Boolean(draft.path.trim()) && (draft.op === "remove" || Boolean(draft.value.trim()));
}

function toOperation({ op, path, value }: OperationDraft): RepairOperation {
  const target = path.trim();
  if (op === "remove") {
    return { op, path: target };
  }
  return { op, path: target, value: op === "set" ? parseSetValue(value) : value.trim() };
}

export function toOperations(drafts: OperationDraft[]): RepairOperation[] {
  return drafts.every(isComplete) ? drafts.map(toOperation) : [];
}
