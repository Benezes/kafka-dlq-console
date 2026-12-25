import { describe, expect, it } from "vitest";
import { changeOperation, newDraft, parseSetValue, toOperations } from "./repairOperations";

describe("repair operations", () => {
  it.each([
    ["PENDING", "PENDING"],
    ["49.9", 49.9],
    ['"49.9"', "49.9"],
    ["null", null],
    ['{"a":1}', { a: 1 }],
  ])("parses %s as JSON or plain text", (text, expected) => {
    expect(parseSetValue(text)).toEqual(expected);
  });

  it("refuses integers the browser would round", () => {
    expect(() => parseSetValue("98765432109876543210")).toThrow(/too large/);
    expect(parseSetValue('"98765432109876543210"')).toBe("98765432109876543210");
  });

  it("sends nothing until every step is complete", () => {
    const cast = { ...newDraft(), path: " amount " };
    expect(toOperations([cast])).toEqual([{ op: "cast", path: "amount", value: "number" }]);
    expect(toOperations([cast, newDraft()])).toEqual([]);
    expect(toOperations([changeOperation(cast, "remove")])).toEqual([{ op: "remove", path: "amount" }]);
    expect(toOperations([changeOperation(cast, "rename")])).toEqual([]);
  });
});
