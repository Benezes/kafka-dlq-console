import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api";
import { inspected, planItem, scanMessage, scanResult } from "../test/fixtures";
import { TriagePage } from "./TriagePage";

vi.mock("../api", async (original) => ({
  ...(await original<typeof import("../api")>()),
  api: {
    scan: vi.fn(),
    inspect: vi.fn(),
    repair: vi.fn(),
    previewReplay: vi.fn(),
    executeReplay: vi.fn(),
    replayBatches: vi.fn(),
    verifyReplay: vi.fn(),
    previewGroupRepair: vi.fn(),
    repairGroup: vi.fn(),
  },
}));

const mocked = vi.mocked(api);
const confluent = { kind: "confluent", schema_id: 42 } as const;

async function open() {
  const user = userEvent.setup();
  render(<TriagePage clusterId={1} topic="orders.DLT" onOpenLicense={() => undefined} />);
  await screen.findByText("JsonParseException");
  return user;
}

async function openWithSelection() {
  const user = await open();
  for (const box of within(screen.getByRole("article")).getAllByRole("checkbox")) {
    await user.click(box);
  }
  return user;
}

beforeEach(() => {
  vi.resetAllMocks();
  mocked.scan.mockResolvedValue(scanResult([scanMessage(4), scanMessage(5, { payload_format: confluent })]));
  mocked.replayBatches.mockResolvedValue([]);
});

describe("TriagePage", () => {
  it("shows grouped exceptions from a read-only scan", async () => {
    await open();
    expect(screen.getByText(/grouped by exception/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Dry-run/i })).toBeDisabled();
    expect(screen.getByText("Avro/Protobuf · schema #42")).toBeInTheDocument();
    expect(screen.getByText("Caused by java.io.IOException")).toBeInTheDocument();
  });

  it("locks the editor and shows hex headers for binary payloads", async () => {
    mocked.inspect.mockResolvedValue(
      inspected({
        editable: false,
        payload_format: confluent,
        working_payload: "00 00 00 00 2a",
        working_headers: [
          { name: "kafka_dlt-original-partition", value: "00000002", encoding: "hex", decoded: 2 },
          { name: "nil", value: "", encoding: "null", decoded: null },
        ],
      }),
    );
    const user = await open();
    await user.click(screen.getAllByRole("button", { name: "Inspect" })[1]);
    expect(await screen.findByText("binary: replay as-is only")).toBeInTheDocument();
    expect(screen.getByLabelText("Payload")).toBeDisabled();
    expect(screen.getByText(/0x00000002/)).toHaveTextContent("0x00000002 = 2");
    expect(screen.getByText("null")).toHaveTextContent(/^null$/);
    expect(screen.queryByRole("button", { name: "Save repair" })).not.toBeInTheDocument();
  });

  it("saves edited text headers and leaves binary headers untouched", async () => {
    const binary = { name: "sig", value: "ff00", encoding: "hex" } as const;
    mocked.inspect.mockResolvedValue(
      inspected({ working_headers: [{ name: "tenant", value: "acme", encoding: "text" }, binary] }),
    );
    const user = await open();
    await user.click(screen.getAllByRole("button", { name: "Inspect" })[0]);
    await user.type(await screen.findByLabelText("Value of tenant"), "-eu");
    await user.click(screen.getByRole("button", { name: "Save repair" }));
    await waitFor(() => expect(mocked.repair).toHaveBeenCalled());
    expect(mocked.repair.mock.calls[0][0]).toMatchObject({
      repaired_headers: [{ name: "tenant", value: "acme-eu", encoding: "text" }, binary],
    });
  });

  it("shows routing, removed headers and newer state in the dry-run", async () => {
    mocked.previewReplay.mockResolvedValue({
      dry_run: true,
      allowed: 1,
      blocked: 1,
      remaining_today: 9,
      items: [
        planItem(4, { target_partition: null, routing_note: "original_partition_missing", headers_removed: ["a", "b"] }),
        planItem(5, { allowed: false, reason: "newer_state_exists", newer_state: "newer", newer_offset: 88 }),
      ],
    });
    const user = await openWithSelection();
    await user.click(screen.getByLabelText("Keep DLQ headers"));
    await user.click(screen.getByRole("button", { name: "Dry-run" }));
    expect(await screen.findByText("→ orders [partition 2]")).toBeInTheDocument();
    expect(screen.getByText("→ orders [partition by key]")).toBeInTheDocument();
    expect(screen.getByText(/Original partition no longer exists/)).toBeInTheDocument();
    expect(screen.getByText("headers removed (2)")).toBeInTheDocument();
    expect(screen.getByText("newer state exists at offset 88")).toBeInTheDocument();
    expect(mocked.previewReplay.mock.calls[0][0].keep_dlq_headers).toBe(true);
    await user.click(screen.getByLabelText("Keep DLQ headers"));
    expect(screen.queryByText("headers removed (2)")).not.toBeInTheDocument();
  });

  it("replays one first, unticks it and verifies the batch", async () => {
    mocked.executeReplay.mockResolvedValue({
      batch_id: "b1",
      canary: true,
      replayed: 1,
      failed: 0,
      skipped: 0,
      items: [{ partition: 0, offset: 4, status: "success", error: "" }],
    });
    mocked.verifyReplay.mockResolvedValue({
      batch_id: "b1",
      replayed: 12,
      processed: 11,
      pending: 0,
      unknown: 0,
      returned: 1,
      returned_items: [{ partition: 0, offset: 37 }],
      consumer_groups: ["billing"],
      scan_complete: true,
    });
    mocked.inspect.mockResolvedValue(inspected({ offset: 37 }));
    const user = await openWithSelection();
    mocked.replayBatches.mockResolvedValue([
      { id: "b1", canary: true, replayed: 1, failed: 0, actor: "op", created_at: "2026-01-01T00:00:00Z" },
    ]);
    await user.click(screen.getByRole("button", { name: "Replay 1 first" }));
    expect(await screen.findByText(/replay the remaining 1/)).toBeInTheDocument();
    expect(mocked.executeReplay.mock.calls[0][0]).toMatchObject({ canary: true, items: [{ offset: 4 }, { offset: 5 }] });
    await waitFor(() => expect(screen.queryByRole("button", { name: "Replay 1 first" })).not.toBeInTheDocument());
    await user.click(await screen.findByRole("button", { name: "Verify replay" }));
    expect(await screen.findByText("12 replayed · 11 processed · 1 returned to DLQ")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Inspect p0 · offset 37" }));
    expect(await screen.findByText("Partition 0 · offset 37")).toBeInTheDocument();
  });

  it("previews and saves a group fix", async () => {
    const items = [{ partition: 0, offset: 4 }];
    mocked.previewGroupRepair.mockResolvedValue({
      group_count: 2,
      examined: 2,
      affected: 1,
      valid: 1,
      invalid: 1,
      invalid_reasons: [{ reason: "binary_payload", count: 1 }],
      items,
      samples: [{ partition: 0, offset: 4, before: '{"amount":"49,90"}', after: '{"amount":49.9}' }],
    });
    mocked.repairGroup.mockResolvedValue({ repaired: 1, unchanged: 0, invalid: 0 });
    const user = await open();
    await user.click(screen.getByRole("button", { name: "Fix group" }));
    expect(screen.getByRole("button", { name: "Save repairs" })).toBeDisabled();
    await user.type(screen.getByLabelText("Field"), "amount");
    expect(await screen.findByText("1 affected · 1 valid · 1 invalid")).toBeInTheDocument();
    expect(screen.getByText("Left unchanged: 1 binary payload")).toBeInTheDocument();
    expect(screen.getByLabelText("After")).toHaveTextContent('{"amount":49.9}');
    expect(mocked.previewGroupRepair).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Save 1 repair" }));
    expect(await screen.findByText("Repaired 1. Not replayed yet.")).toBeInTheDocument();
    expect(mocked.repairGroup.mock.calls[0][0]).toMatchObject({
      items,
      operations: [{ op: "cast", path: "amount", value: "number" }],
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
