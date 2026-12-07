import type { DashboardStats, Scan, ScanList } from "../types/api";

// Defensive normalization. The UI must never crash because a response is missing a field
// (older backend, partially migrated database, or a future schema change). Missing arrays become [],
// missing numbers become 0, and a missing root_folders is rebuilt from the legacy root_folder.
const arr = <T,>(v: unknown): T[] => (Array.isArray(v) ? (v as T[]) : []);
const num = (v: unknown): number => (typeof v === "number" && Number.isFinite(v) ? v : 0);

export function normalizeScan(raw: unknown): Scan {
  const s = (raw ?? {}) as Partial<Scan> & { root_folder?: string };
  const folders = arr<string>(s.root_folders);
  return {
    ...(s as Scan),
    root_folders: folders.length ? folders : s.root_folder ? [s.root_folder] : [],
    total_bytes: num(s.total_bytes),
    total_files: num(s.total_files),
    duplicate_groups: num(s.duplicate_groups),
    duplicate_files: num(s.duplicate_files),
    recoverable_bytes: num(s.recoverable_bytes),
  };
}

export function normalizeScanList(raw: unknown): ScanList {
  const r = (raw ?? {}) as Partial<ScanList>;
  const items = arr<unknown>(r.items).map(normalizeScan);
  return { total: typeof r.total === "number" ? r.total : items.length, items };
}

export function normalizeDashboard(raw: unknown): DashboardStats {
  const d = (raw ?? {}) as Partial<DashboardStats>;
  const t = (d.totals ?? {}) as Partial<DashboardStats["totals"]>;
  const a = (d.recent_activity ?? {}) as Partial<DashboardStats["recent_activity"]>;
  const c = (d.cleanup ?? {}) as Partial<DashboardStats["cleanup"]>;
  const kind = (k?: { count?: number; bytes?: number }) => ({ count: num(k?.count), bytes: num(k?.bytes) });
  return {
    has_data: Boolean(d.has_data) && d.latest_scan != null,
    cleanup: { large: kind(c.large), junk: kind(c.junk), empty_folder: kind(c.empty_folder) },
    latest_scan: d.latest_scan ? normalizeScan(d.latest_scan) : null,
    recent_scans: arr<unknown>(d.recent_scans).map(normalizeScan),
    file_type_distribution: arr(d.file_type_distribution),
    storage_by_type: arr(d.storage_by_type),
    scan_activity: arr(d.scan_activity),
    recent_activity: { deletions: arr(a.deletions), similarity_runs: arr(a.similarity_runs) },
    totals: {
      total_bytes_latest: num(t.total_bytes_latest), scans: num(t.scans), completed_scans: num(t.completed_scans),
      running_scans: num(t.running_scans), files_moved_to_recycle_bin: num(t.files_moved_to_recycle_bin),
      bytes_moved_to_recycle_bin: num(t.bytes_moved_to_recycle_bin),
    },
  };
}
