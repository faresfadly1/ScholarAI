import { describe, expect, it } from "vitest";
import { onlyToCheck, requirementKind } from "../lib/fit";

describe("requirement labels", () => {
  it("never calls an unread sentence required or preferred", () => {
    expect(requirementKind({ mandatory: false, conditions: { unread: true } })).toBe("TO CHECK");
    expect(requirementKind({ mandatory: true, conditions: {} })).toBe("REQUIRED");
    expect(requirementKind({ mandatory: false })).toBe("PREFERRED");
  });

  it("groups only undecidable statements, never a real requirement", () => {
    expect(onlyToCheck({ status: "MANUAL_REVIEW", criterion: { category: "other" } })).toBe(true);
    expect(onlyToCheck({ status: "MANUAL_REVIEW", criterion: { category: "nationality" } })).toBe(
      false,
    );
    expect(onlyToCheck({ status: "NOT_SATISFIED", criterion: { category: "other" } })).toBe(false);
  });
});
