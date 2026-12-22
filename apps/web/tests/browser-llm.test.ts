import { describe, expect, it } from "vitest";
import { onDeviceError } from "../lib/browser-llm";

describe("on-device model failures", () => {
  it("explains a full or private-window storage limit", () => {
    // WebLLM's worker rejects with a plain string, which has no `message` to show.
    const error = onDeviceError("QuotaExceededError: Quota exceeded.");
    expect(error).toBeInstanceOf(Error);
    expect(error.message).toMatch(/private/i);
    expect(error.message).toMatch(/storage/i);
  });

  it("recognises the same limit when it is reported as an error object", () => {
    const quota = Object.assign(new Error("Quota exceeded."), { name: "QuotaExceededError" });
    expect(onDeviceError(quota).message).toMatch(/private/i);
  });

  it("never leaves the visitor with an empty message", () => {
    expect(onDeviceError("Device was lost").message).toContain("Device was lost");
    for (const value of ["", undefined, null, new Error("")])
      expect(onDeviceError(value).message.length).toBeGreaterThan(20);
  });

  it("keeps ordinary errors unchanged", () => {
    const error = new Error("Your session expired.");
    expect(onDeviceError(error)).toBe(error);
  });
});
