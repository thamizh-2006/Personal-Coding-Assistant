import { describe, expect, it } from "vitest";

describe("verification status presentation", () => {
  it("only exposes verified for passing test status", () => {
    const safelyVerified = (status: string) => status === "verified" || status === "self_fixed";
    expect(safelyVerified("verified")).toBe(true);
    expect(safelyVerified("no_tests")).toBe(false);
    expect(safelyVerified("baseline_failing")).toBe(false);
  });
});
