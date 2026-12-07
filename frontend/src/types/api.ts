// Mirrors backend/app/schemas.py and the dashboard payload in backend/app/api/system.py.
export interface Scan {
  id: number; scan_name: string; root_folder: string; root_folders: string[]; scan_status: string; total_bytes: number;
  total_files: number; duplicate_groups: number; duplicate_files: number; recoverable_bytes: number;
  started_at: string | null; completed_at: string | null; created_at: string;
}
export interface ScanList { total: number; items: Scan[] }
export interface ScanCreate {
  root_folders: string[]; files?: string[]; scan_name?: string; recursive: boolean; extensions: string[]; excluded_dirs: string[]; large_file_mb?: number;
}
export interface ScanErrorItem { file_path: string; error_message: string; created_at: string }
export interface Progress {
  scan_id: number; status: string; phase: string; files_discovered: number;
  files_processed?: number; files_to_hash?: number; current_file?: string | null;
  percent: number | null; elapsed_seconds: number | null; duplicate_groups?: number; recoverable_bytes?: number;
}
export interface GroupFile {
  file_id: number; filename: string; file_path: string; extension: string; file_size: number;
  sha256_hash: string; modified_at: string | null; suggested_keep: boolean; exists_on_disk: boolean | null;
}
export interface Group {
  id: number; scan_id: number; sha256_hash: string; file_size: number; duplicate_count: number;
  recoverable_bytes: number; files: GroupFile[];
}
export interface GroupList { scan_id: number | null; total: number; items: Group[] }
export interface DashboardStats {
  has_data: boolean; cleanup: CleanupCounts; latest_scan: Scan | null; recent_scans: Scan[];
  file_type_distribution: { extension: string; file_count: number; bytes: number }[];
  storage_by_type: { extension: string; file_count: number; bytes: number }[];
  scan_activity: { date: string; scans: number; files_scanned: number }[];
  recent_activity: {
    deletions: { file_path: string; status: string; file_size: number; at: string }[];
    similarity_runs: { id: number; scan_id: number; status: string; group_count: number; at: string }[];
  };
  totals: { total_bytes_latest: number; scans: number; completed_scans: number; running_scans: number;
            files_moved_to_recycle_bin: number; bytes_moved_to_recycle_bin: number };
}
export interface DeletionRequest { scan_id: number; file_ids: number[] }
export interface PreviewOut {
  scan_id: number; count: number; total_bytes: number;
  files: { file_id: number; filename: string; file_path: string; file_size: number }[];
}
export interface ConfirmOut {
  scan_id: number; requested: number; succeeded: number; failed: number;
  results: { file_id: number; file_path: string; success: boolean; message: string }[]; scan: Scan;
}
export interface Settings {
  theme: "light" | "dark" | "system"; default_recursive: boolean;
  default_extensions: string[]; excluded_dirs: string[];
}

// ---- analytics ----
export interface AnalyticsOverview {
  has_data: boolean; scan: Scan | null;
  lifetime: { scans: number; completed_scans: number; average_scan_seconds: number | null; total_files_scanned: number };
  totals: null | {
    files: number; bytes: number; duplicate_groups: number; duplicate_files: number; recoverable_bytes: number;
    duplicate_file_percent: number; recoverable_percent: number; duration_seconds: number | null;
  };
}
export interface FileTypeStat {
  extension: string; file_count: number; bytes: number; percent_of_bytes: number;
  duplicate_extra_files: number; duplicate_recoverable_bytes: number;
}
export interface FileTypes { has_data: boolean; scan_id: number | null; available: boolean; total_bytes?: number; total_types?: number; items: FileTypeStat[] }
export interface HistoryPoint {
  scan_id: number; scan_name: string; completed_at: string | null; files: number; bytes: number; duplicate_groups: number;
  duplicate_files: number; recoverable_bytes: number; duration_seconds: number | null; files_per_second: number | null;
}

// ---- similarity ----
export interface SimilarityRun {
  id: number; scan_id: number; threshold: number; status: string; documents_found: number; documents_compared: number;
  documents_skipped: number; exact_duplicates_excluded: number; group_count: number; error_message: string | null;
  started_at: string; completed_at: string | null;
  progress: { phase: string; processed: number; total: number; current_file: string | null; elapsed_seconds: number } | null;
}
export interface SimilarityFile { id: number; file_path: string; filename: string; file_size: number }
export interface SimilarityGroup {
  id: number; run_id: number; file_count: number; min_score: number; avg_score: number;
  files: SimilarityFile[]; pairs: { file_a_id: number; file_b_id: number; score: number }[];
}
export interface SimilarityGroupList { run_id: number; total: number; items: SimilarityGroup[] }
export interface SimilarityComparison {
  score: number; shared_terms: string[]; only_in_a: string[]; only_in_b: string[]; excerpt_a: string; excerpt_b: string;
  file_a: SimilarityFile; file_b: SimilarityFile;
}

// ---- local agent ----
export interface SiblingFolder { name: string; path: string; readable: boolean; reason: string | null }
export interface SiblingList { folder: string; parent: string; siblings: SiblingFolder[] }
export interface LocalInfo { platform: string; drives: string[]; folder_picker: boolean }

// ---- cleanup: large files, junk files, empty folders ----
export type CleanupKind = "large" | "junk" | "empty_folder";
export interface CleanupCounts { large: { count: number; bytes: number }; junk: { count: number; bytes: number }; empty_folder: { count: number; bytes: number } }
export interface CleanupSummary extends CleanupCounts { scan_id: number | null; has_data: boolean; large_threshold_bytes: number }
export interface CleanupItem { id: number; kind: CleanupKind; filename: string; path: string; size: number; reason: string; modified_at: string | null }
export interface CleanupList { scan_id: number | null; kind: CleanupKind; total: number; total_bytes: number; items: CleanupItem[] }
export interface CleanupRequest { scan_id: number; item_ids: number[] }
export interface CleanupPreview {
  scan_id: number; count: number; will_move: number; skipped: number; total_bytes: number;
  items: { id: number; kind: CleanupKind; path: string; size: number; will_move: boolean; problem: string | null }[];
}
export interface CleanupConfirmOut {
  scan_id: number; requested: number; succeeded: number; failed: number;
  results: { id: number; path: string; success: boolean; message: string }[];
}

export type EmptyFolderStatus = "ready" | "deleted" | "skipped" | "failed";
export interface EmptyFolderResult { id: number; path: string; status: EmptyFolderStatus; message: string }
export interface EmptyFolderPreview { scan_id: number; count: number; will_delete: number; skipped: number; failed: number; items: EmptyFolderResult[] }
export interface EmptyFolderDeleteOut { scan_id: number; processed: number; deleted: number; skipped: number; failed: number; results: EmptyFolderResult[] }

// ---- uploads (files dropped in the browser are staged as copies, then scanned with the normal scan API) ----
export interface UploadLimits { max_file_bytes: number; max_files: number; max_total_bytes: number; blocked_extensions: string[] }
export interface UploadBatch { batch_id: string; folder: string }
export interface UploadedFile { name: string; size: number }

// ---- cross-folder duplicate detection (local index of authorized folders) ----
export interface LibraryFolder { id: number; path: string; authorized_at: string; last_indexed_at: string | null; file_count: number }
export interface LibraryJob { status: "idle" | "running" | "completed" | "cancelled" | "failed"; current_folder_id: number | null; done_folders: number; total_folders: number; progress: { seen?: number; hashed?: number; reused?: number }; errors: { path: string; message: string }[]; message: string }
export interface LibrarySource { path: string; filename: string }
export interface LibraryOther extends LibrarySource { folder: string }
export interface LibraryMatch { sha256: string; file_size: number; extension: string; kind: string; status: string; message: string; copies: number; source_files: LibrarySource[]; other_files: LibraryOther[] }
export interface LibraryMatches { folder: LibraryFolder; total: number; items: LibraryMatch[]; compared_folders: number; indexed: boolean }
export interface LibraryCheck { groups: LibraryMatch[]; total: number; checked: number; skipped: { filename: string; reason: string }[]; indexed_folders: number }
