import { blockReasonLabel } from "./status";

export type Cluster = {
  id: number;
  name: string;
  bootstrap_servers: string;
  security_protocol: string;
  sasl_mechanism: string;
  has_username: boolean;
  has_password: boolean;
  has_ssl_ca: boolean;
  strip_headers: string[];
};

export type PayloadFormat = {
  kind: "text" | "binary" | "confluent";
  schema_id: number | null;
};

export type HeaderEntry = {
  name: string;
  value: string;
  encoding: "text" | "hex" | "null";
  decoded?: number | null;
};

export type Coord = { partition: number; offset: number };

export type LicenseStatus = {
  plan: string;
  customer: string;
  max_clusters: number;
  max_active_dlq_topics: number;
  max_replays_per_day: number;
  replays_used_today: number;
  expires_at: string | null;
};

export type GroupedScan = {
  cluster_id: number;
  topic: string;
  message_count: number;
  group_count: number;
  groups: Array<{
    group_key: string;
    source: string;
    exception_type: string;
    cause: string;
    message: string;
    count: number;
    messages: Array<{
      partition: number;
      offset: number;
      timestamp: number;
      key: string | null;
      original_topic: string;
      replayed: boolean;
      repaired: boolean;
      status: string;
      payload_kind: string;
      payload_format: PayloadFormat;
    }>;
  }>;
  page: number;
  page_size: number;
  page_count: number;
};

export type InspectedMessage = {
  cluster_id: number;
  topic: string;
  partition: number;
  offset: number;
  timestamp: number;
  key: string | null;
  headers: HeaderEntry[];
  payload: string;
  payload_format: PayloadFormat;
  payload_bytes: number;
  editable: boolean;
  formatted: { kind: string; formatted: string };
  exception: {
    source: string;
    exception_type: string;
    cause: string;
    message: string;
    original_topic: string;
    original_partition: number | null;
    original_offset: number | null;
  };
  repair: null | {
    repaired_payload: string;
    repaired_headers: HeaderEntry[];
    updated_at: string;
  };
  working_payload: string;
  working_headers: HeaderEntry[];
  replayed: boolean;
  repaired: boolean;
  status: string;
  payload_kind: string;
  working_payload_kind: string;
  tombstone: boolean;
};

export type ReplayPreviewItem = Coord & {
  allowed: boolean;
  reason: string;
  duplicate: boolean;
  target_topic: string;
  target_partition: number | null;
  routing_note: string;
  headers_removed: string[];
  newer_state: "not_checked" | "clear" | "newer" | "unknown";
  newer_state_detail: string;
  newer_offset: number | null;
};

export type ReplayRequest = {
  cluster_id: number;
  topic: string;
  items: Coord[];
  force: boolean;
  force_reason: string;
  keep_dlq_headers: boolean;
  canary?: boolean;
};

export type ReplayResult = {
  batch_id: string;
  canary: boolean;
  replayed: number;
  failed: number;
  skipped: number;
  items: Array<Coord & { status: string; error: string }>;
};

export type ReplayBatch = {
  id: string;
  canary: boolean;
  replayed: number;
  failed: number;
  actor: string;
  created_at: string;
};

export type ReplayVerification = {
  batch_id: string;
  replayed: number;
  processed: number;
  pending: number;
  unknown: number;
  returned: number;
  returned_items: Coord[];
  consumer_groups: string[];
  scan_complete: boolean;
};

export type RepairOperation = {
  op: "set" | "rename" | "remove" | "cast";
  path: string;
  value?: unknown;
};

export type GroupRepairRequest = {
  cluster_id: number;
  topic: string;
  group_key: string;
  operations: RepairOperation[];
};

export type GroupRepairPreview = {
  group_count: number;
  examined: number;
  affected: number;
  valid: number;
  invalid: number;
  invalid_reasons: Array<{ reason: string; count: number }>;
  items: Coord[];
  samples: Array<Coord & { before: string; after: string }>;
};

export class ApiError extends Error {
  code: string;

  constructor(message: string, code: string) {
    super(message);
    this.code = code;
  }
}

function csrfToken(): string {
  const match = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

const MAX_LISTED_REASONS = 3;

type BlockedItem = Partial<Coord> & { reason?: string; newer_offset?: number | null };

function describeBlockedItems(items: unknown): string {
  if (!Array.isArray(items)) {
    return "";
  }
  const blocked = (items as BlockedItem[]).filter((item) => item.reason);
  const listed = blocked
    .slice(0, MAX_LISTED_REASONS)
    .map((item) => `p${item.partition} · offset ${item.offset}: ${blockReasonLabel(item.reason ?? "", item.newer_offset)}`);
  if (blocked.length > listed.length) {
    listed.push(`and ${blocked.length - listed.length} more`);
  }
  return listed.join("; ");
}

function post<T>(path: string, payload: unknown): Promise<T> {
  return request<T>(path, { method: "POST", body: JSON.stringify(payload) });
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  const method = (init.method || "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD") {
    headers.set("X-CSRFToken", csrfToken());
  }
  const response = await fetch(path, { ...init, headers, credentials: "include" });
  if (response.status === 204) {
    return undefined as T;
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const itemReasons = describeBlockedItems(data.items);
    const detail = data.detail || "Request failed";
    const message = data.code === "license_limit" || !itemReasons ? detail : `${detail} ${itemReasons}`;
    throw new ApiError(message, data.code || "request_failed");
  }
  return data as T;
}

export const api = {
  csrf: () => request<{ detail: string }>("/api/csrf/"),
  login: (username: string, password: string) =>
    request<{ username: string }>("/api/auth/login/", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  logout: () => request("/api/auth/logout/", { method: "POST" }),
  me: () => request<{ username: string }>("/api/auth/me/"),
  license: () => request<LicenseStatus>("/api/license/"),
  installLicense: (license_key: string) =>
    request<LicenseStatus>("/api/license/install/", {
      method: "POST",
      body: JSON.stringify({ license_key }),
    }),
  clusters: () => request<Cluster[]>("/api/clusters/"),
  createCluster: (payload: Record<string, string>) =>
    request<Cluster>("/api/clusters/", { method: "POST", body: JSON.stringify(payload) }),
  updateStripHeaders: (id: number, strip_headers: string[]) =>
    request<Cluster>(`/api/clusters/${id}/`, { method: "PATCH", body: JSON.stringify({ strip_headers }) }),
  testCluster: (id: number) =>
    request<{ ok: boolean; broker_count: number }>(`/api/clusters/${id}/test/`, { method: "POST" }),
  topics: (id: number) => request<{ topics: string[] }>(`/api/clusters/${id}/topics/`),
  dlqTopics: (id: number) =>
    request<Array<{ id: number; name: string; is_active: boolean }>>(`/api/clusters/${id}/dlq-topics/`),
  addDlqTopic: (id: number, name: string) =>
    request(`/api/clusters/${id}/dlq-topics/`, {
      method: "POST",
      body: JSON.stringify({ name, is_active: true }),
    }),
  scan: (clusterId: number, topic: string, page = 1) =>
    request<GroupedScan>(
      `/api/triage/scan/?cluster_id=${clusterId}&topic=${encodeURIComponent(topic)}&page=${page}`,
    ),
  inspect: (clusterId: number, topic: string, partition: number, offset: number) =>
    request<InspectedMessage>(
      `/api/triage/messages/?cluster_id=${clusterId}&topic=${encodeURIComponent(topic)}&partition=${partition}&offset=${offset}`,
    ),
  repair: (payload: Record<string, unknown>) =>
    request("/api/triage/repairs/", { method: "POST", body: JSON.stringify(payload) }),
  previewGroupRepair: (payload: GroupRepairRequest) =>
    post<GroupRepairPreview>("/api/triage/groups/preview/", payload),
  repairGroup: (payload: GroupRepairRequest & { items: Coord[] }) =>
    post<{ repaired: number; unchanged: number; invalid: number }>("/api/triage/groups/repair/", payload),
  previewReplay: (payload: ReplayRequest) =>
    post<{ dry_run: boolean; allowed: number; blocked: number; remaining_today: number; items: ReplayPreviewItem[] }>(
      "/api/replay/preview/",
      payload,
    ),
  executeReplay: (payload: ReplayRequest) => post<ReplayResult>("/api/replay/execute/", payload),
  replayBatches: (clusterId: number, topic: string) =>
    request<ReplayBatch[]>(`/api/replay/batches/?cluster_id=${clusterId}&topic=${encodeURIComponent(topic)}`),
  verifyReplay: (batchId: string) => post<ReplayVerification>(`/api/replay/batches/${batchId}/verify/`, {}),
  audit: () =>
    request<
      Array<{
        id: number;
        actor: string;
        action: string;
        status: string;
        dlq_topic: string;
        offset: number | null;
        target_topic: string;
        detail: Record<string, unknown>;
        created_at: string;
      }>
    >("/api/audit/?limit=200"),
};
