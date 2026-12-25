import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "./api";
import { replayNotes, verificationLine } from "./status";
import { planItem } from "./test/fixtures";

afterEach(() => vi.unstubAllGlobals());

describe("replay messages", () => {
  it("caps the blocked offsets listed in an error", async () => {
    const items = Array.from({ length: 20 }, (_, offset) => ({
      partition: 0,
      offset,
      reason: "newer_state_exists",
      newer_offset: offset + 100,
    }));
    const response = new Response(JSON.stringify({ detail: "Blocked.", code: "replay_blocked", items }), { status: 409 });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
    await expect(api.verifyReplay("b1")).rejects.toThrow(
      "Blocked. p0 · offset 0: newer state exists at offset 100; p0 · offset 1: newer state exists at offset 101; p0 · offset 2: newer state exists at offset 102; and 17 more",
    );
  });

  it("reports an unknown newer state as a warning", () => {
    const item = planItem(1, { newer_state: "unknown", newer_state_detail: "retention_passed" });
    expect(replayNotes(item)).toEqual(["Newer state unknown: retention has passed the original offset"]);
  });

  it("adds pending, unknown and incomplete results to the verification line", () => {
    const line = verificationLine({
      batch_id: "b1",
      replayed: 5,
      processed: 1,
      pending: 2,
      unknown: 1,
      returned: 1,
      returned_items: [],
      consumer_groups: [],
      scan_complete: false,
    });
    expect(line).toBe(
      "5 replayed · 1 processed · 1 returned to DLQ · 2 pending · 1 without consumer progress · DLQ scan incomplete",
    );
  });
});
