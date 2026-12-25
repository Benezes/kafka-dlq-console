import type { GroupedScan, InspectedMessage, ReplayPreviewItem } from "../api";

export type ScanGroup = GroupedScan["groups"][number];

export function scanMessage(offset: number, change: Partial<ScanGroup["messages"][number]> = {}): ScanGroup["messages"][number] {
  return {
    partition: 0,
    offset,
    timestamp: 1,
    key: "k",
    original_topic: "orders",
    replayed: false,
    repaired: false,
    status: "open",
    payload_kind: "value",
    payload_format: { kind: "text", schema_id: null },
    ...change,
  };
}

export function scanResult(messages: ScanGroup["messages"]): GroupedScan {
  return {
    cluster_id: 1,
    topic: "orders.DLT",
    message_count: messages.length,
    group_count: 1,
    page: 1,
    page_size: 50,
    page_count: 1,
    groups: [
      {
        group_key: "JsonParseException|bad",
        source: "spring-kafka",
        exception_type: "JsonParseException",
        cause: "java.io.IOException",
        message: "bad json",
        count: messages.length,
        messages,
      },
    ],
  };
}

export function inspected(change: Partial<InspectedMessage> = {}): InspectedMessage {
  return {
    cluster_id: 1,
    topic: "orders.DLT",
    partition: 0,
    offset: 4,
    timestamp: 1,
    key: "k",
    headers: [],
    payload: "{}",
    payload_format: { kind: "text", schema_id: null },
    payload_bytes: 2,
    editable: true,
    formatted: { kind: "json", formatted: "{}" },
    exception: {
      source: "spring-kafka",
      exception_type: "JsonParseException",
      cause: "",
      message: "bad json",
      original_topic: "orders",
      original_partition: 2,
      original_offset: 9,
    },
    repair: null,
    working_payload: "{}",
    working_headers: [],
    replayed: false,
    repaired: false,
    status: "open",
    payload_kind: "value",
    working_payload_kind: "value",
    tombstone: false,
    ...change,
  };
}

export function planItem(offset: number, change: Partial<ReplayPreviewItem> = {}): ReplayPreviewItem {
  return {
    partition: 0,
    offset,
    allowed: true,
    reason: "",
    duplicate: false,
    target_topic: "orders",
    target_partition: 2,
    routing_note: "",
    headers_removed: [],
    newer_state: "clear",
    newer_state_detail: "",
    newer_offset: null,
    ...change,
  };
}
