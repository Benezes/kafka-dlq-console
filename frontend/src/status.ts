import type { PayloadFormat, ReplayPreviewItem, ReplayVerification } from "./api";

export function statusLabel(status: string): string {
  if (status === "repaired") {
    return "repaired, not replayed";
  }
  if (status === "replayed") {
    return "replayed";
  }
  if (status === "repaired_after_replay") {
    return "repaired after replay";
  }
  if (status === "replayed_after_repair") {
    return "replayed after repair";
  }
  return "open";
}

export function payloadKindLabel(kind: string): string {
  if (kind === "tombstone") {
    return "tombstone";
  }
  if (kind === "null") {
    return "null payload";
  }
  return "";
}

export function payloadFormatLabel(format: PayloadFormat): string {
  if (format.kind === "confluent") {
    return `Avro/Protobuf · schema #${format.schema_id}`;
  }
  return format.kind === "binary" ? "binary" : "";
}

export function blockReasonLabel(reason: string, newerOffset?: unknown): string {
  if (reason === "newer_state_exists") {
    return typeof newerOffset === "number" ? `newer state exists at offset ${newerOffset}` : "newer state exists";
  }
  if (reason === "already_replayed") {
    return "already replayed (deduplication guard)";
  }
  if (reason === "daily_limit_exceeded") {
    return "daily limit exceeded";
  }
  if (reason === "invalid_payload") {
    return "invalid payload";
  }
  return reason || "blocked";
}

export function auditReason(detail: Record<string, unknown> | undefined): string {
  if (!detail) {
    return "";
  }
  const reason = detail.reason || detail.message || detail.error || detail.code;
  return typeof reason === "string" ? reason : "";
}

const ROUTING_NOTES: Record<string, string> = {
  different_topic: "Different topic, partition chosen by key",
  original_partition_unknown: "Original partition unknown, partition chosen by key",
  original_partition_missing: "Original partition no longer exists, partition chosen by key",
  target_topic_missing: "Target topic not found on the cluster",
};

const NEWER_STATE_DETAILS: Record<string, string> = {
  retention_passed: "retention has passed the original offset",
  scan_limit_reached: "the scan limit was reached",
  source_unavailable: "the original topic could not be read",
};

const REPAIR_REASONS: Record<string, string> = {
  ambiguous_number: "ambiguous number",
  not_a_number: "not a number",
  not_an_integer: "not an integer",
  not_a_scalar: "not a single value",
  not_a_boolean: "not a boolean",
  not_a_string: "not a string",
  path_not_found: "field not found",
  target_field_exists: "target field already exists",
  duplicate_keys: "duplicate JSON keys",
  invalid_json: "invalid JSON",
  not_a_json_object: "not a JSON object",
  tombstone: "tombstone",
  binary_payload: "binary payload",
  payload_too_large: "payload too large",
};

export function routingLabel(item: ReplayPreviewItem): string {
  const partition = item.target_partition === null ? "by key" : item.target_partition;
  return `→ ${item.target_topic} [partition ${partition}]`;
}

export function replayNotes(item: ReplayPreviewItem): string[] {
  const notes = [];
  if (item.routing_note) {
    notes.push(ROUTING_NOTES[item.routing_note] ?? item.routing_note);
  }
  if (item.newer_state === "newer" && item.reason !== "newer_state_exists") {
    notes.push(`Newer state exists at offset ${item.newer_offset}`);
  }
  if (item.newer_state === "unknown") {
    notes.push(`Newer state unknown: ${NEWER_STATE_DETAILS[item.newer_state_detail] ?? "not checked"}`);
  }
  return notes;
}

export function repairReasonLabel(reason: string): string {
  return REPAIR_REASONS[reason] ?? reason;
}

export function verificationLine(result: ReplayVerification): string {
  const parts = [
    `${result.replayed} replayed`,
    `${result.processed} processed`,
    `${result.returned} returned to DLQ`,
  ];
  if (result.pending) {
    parts.push(`${result.pending} pending`);
  }
  if (result.unknown) {
    parts.push(`${result.unknown} without consumer progress`);
  }
  if (!result.scan_complete) {
    parts.push("DLQ scan incomplete");
  }
  return parts.join(" · ");
}
