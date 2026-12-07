import { describe, expect, it } from "vitest";
import { durationSeconds, formatBytes, formatDuration } from "./format";

describe("format helpers", () => {
  it("formats bytes", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(1536)).toBe("1.5 KB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 MB");
  });
  it("computes durations from naive UTC timestamps", () => {
    expect(durationSeconds("2026-01-01T00:00:00", "2026-01-01T00:01:30")).toBe(90);
    expect(durationSeconds(null, "2026-01-01T00:01:30")).toBeNull();
    expect(formatDuration(90)).toBe("1 min 30 s");
  });
});
