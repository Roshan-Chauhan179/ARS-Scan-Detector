import { describe, expect, it } from "vitest";
import { normalizeDashboard, normalizeScan, normalizeScanList } from "./normalize";

const legacyScan = { id: 1, scan_name: "Docs", root_folder: "C:\\Docs", scan_status: "completed", total_files: 5, duplicate_groups: 1, duplicate_files: 1, recoverable_bytes: 10, started_at: null, completed_at: null, created_at: "2026-01-01T00:00:00" };

describe("response normalization (prevents render crashes on older or partial responses)", () => {
  it("rebuilds root_folders from the legacy root_folder and defaults total_bytes", () => {
    const s = normalizeScan(legacyScan);
    expect(s.root_folders).toEqual(["C:\\Docs"]); expect(s.total_bytes).toBe(0);
  });
  it("keeps root_folders when the backend provides them", () => {
    expect(normalizeScan({ ...legacyScan, root_folders: ["A", "B"] }).root_folders).toEqual(["A", "B"]);
  });
  it("survives an empty or null scan object", () => {
    expect(normalizeScan(null).root_folders).toEqual([]); expect(normalizeScan({}).total_files).toBe(0);
  });
  it("gives a legacy dashboard payload every field the page reads", () => {
    const d = normalizeDashboard({ has_data: true, latest_scan: legacyScan, recent_scans: [legacyScan], file_type_distribution: [], totals: { scans: 1 } });
    expect(d.storage_by_type).toEqual([]); expect(d.scan_activity).toEqual([]);
    expect(d.recent_activity.deletions).toEqual([]); expect(d.recent_activity.similarity_runs).toEqual([]);
    expect(d.totals.total_bytes_latest).toBe(0); expect(d.latest_scan!.root_folders.join(", ")).toBe("C:\\Docs");
    expect(d.recent_scans[0].root_folders).toEqual(["C:\\Docs"]);
  });
  it("treats has_data without a latest scan as no data", () => {
    expect(normalizeDashboard({ has_data: true, latest_scan: null }).has_data).toBe(false);
  });
  it("handles garbage input without throwing", () => {
    expect(normalizeDashboard(undefined).recent_scans).toEqual([]); expect(normalizeDashboard("x").has_data).toBe(false);
    expect(normalizeScanList({ items: "nope" })).toEqual({ total: 0, items: [] });
  });
  it("fills missing cleanup counts with zeros so the dashboard never crashes on an older backend", () => {
    const d = normalizeDashboard({ has_data: true, latest_scan: legacyScan });
    expect(d.cleanup).toEqual({ large: { count: 0, bytes: 0 }, junk: { count: 0, bytes: 0 }, empty_folder: { count: 0, bytes: 0 } });
    expect(normalizeDashboard({ cleanup: { junk: { count: 3, bytes: 9 } } }).cleanup.junk).toEqual({ count: 3, bytes: 9 });
  });
});
