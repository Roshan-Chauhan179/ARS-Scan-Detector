import type * as T from "../types/api";
import { normalizeDashboard, normalizeScan, normalizeScanList } from "./normalize";

// Empty in development (Vite proxies /api). Set VITE_API_BASE for a packaged build. Never put secrets here.
export const API_BASE: string = import.meta.env.VITE_API_BASE ?? "";

export class ApiError extends Error {
  constructor(public status: number, message: string, public details?: unknown) { super(message); }
}

export const REQUEST_TIMEOUT_MS = 20000;

async function req<T>(path: string, init?: RequestInit, timeoutMs = REQUEST_TIMEOUT_MS): Promise<T> {
  // A request that never answers must end in an error state, not an endless loading spinner.
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeoutMs);
  let res: Response;
  try {
    res = await fetch(API_BASE + path, { ...init, signal: ctl.signal, headers: { "Content-Type": "application/json", ...init?.headers } });
  } catch {
    clearTimeout(timer);
    throw new ApiError(0, ctl.signal.aborted ? "The ARS backend did not respond in time. Check that it is running and try again." : "The ARS backend is not reachable. Start it and try again.");
  }
  clearTimeout(timer);
  if (!res.ok) {
    let message = res.statusText, details: unknown, fromBackend = false;
    try { const j = await res.json(); message = j?.error?.message ?? message; details = j?.error?.details; fromBackend = typeof j?.error?.message === "string"; } catch { /* non-JSON body */ }
    // A 5xx without the backend's JSON error body usually comes from the dev proxy or a crashed server, not from the API itself.
    if (!fromBackend && res.status >= 500) message = `The ARS backend returned HTTP ${res.status} without details. Check that it is running on the port the proxy expects and that the database was migrated (alembic upgrade head). See the backend console for the error.`;
    throw new ApiError(res.status, message, details);
  }
  return (await res.json()) as T;
}
export const _req = req; // exported for unit tests
const post = <T>(path: string, body: unknown) => req<T>(path, { method: "POST", body: JSON.stringify(body) });

/** Upload one file as a raw request body. XMLHttpRequest is used because fetch cannot report upload progress. */
export function uploadFile(batchId: string, file: File, onProgress: (fraction: number) => void, signal?: AbortSignal): Promise<T.UploadedFile> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", `${API_BASE}/api/uploads/batches/${batchId}/files?name=${encodeURIComponent(file.name)}`);
    xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.timeout = 30 * 60 * 1000; // large files on slow disks; the user can cancel at any time
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
    xhr.onload = () => {
      let body: { error?: { message?: string } } | null = null;
      try { body = JSON.parse(xhr.responseText); } catch { /* non-JSON body */ }
      if (xhr.status >= 200 && xhr.status < 300) { onProgress(1); resolve(body as unknown as T.UploadedFile); return; }
      const msg = body?.error?.message ?? (xhr.status >= 500 ? `The ARS backend returned HTTP ${xhr.status}. Check that it is running.` : xhr.statusText || "Upload failed");
      reject(new ApiError(xhr.status, msg));
    };
    xhr.onerror = () => reject(new ApiError(0, "The ARS backend is not reachable. Start it and try again."));
    xhr.ontimeout = () => reject(new ApiError(0, "The upload took too long and was stopped."));
    xhr.onabort = () => reject(new ApiError(0, "Upload cancelled."));
    if (signal) { if (signal.aborted) { reject(new ApiError(0, "Upload cancelled.")); return; } signal.addEventListener("abort", () => xhr.abort(), { once: true }); }
    xhr.send(file);
  });
}

export const api = {
  health: () => req<{ status: string }>("/api/health"),
  dashboard: () => req<unknown>("/api/dashboard/stats").then(normalizeDashboard),
  scans: (limit = 25, offset = 0, status?: string) =>
    req<unknown>(`/api/scans?limit=${limit}&offset=${offset}${status ? `&status=${encodeURIComponent(status)}` : ""}`).then(normalizeScanList),
  createScan: (b: T.ScanCreate) => post<unknown>("/api/scans", b).then(normalizeScan),
  cancelScan: (id: number) => post<{ scan_id: number; status: string }>(`/api/scans/${id}/cancel`, {}),
  scanErrors: (id: number) => req<T.ScanErrorItem[]>(`/api/scans/${id}/errors`),
  duplicates: (limit: number, offset: number, extension?: string) =>
    req<T.GroupList>(`/api/duplicates?limit=${limit}&offset=${offset}${extension ? `&extension=${encodeURIComponent(extension)}` : ""}`),
  group: (id: number) => req<T.Group>(`/api/duplicates/${id}`),
  preview: (b: T.DeletionRequest) => post<T.PreviewOut>("/api/deletion/preview", b),
  confirm: (b: T.DeletionRequest) => post<T.ConfirmOut>("/api/deletion/confirm", { ...b, confirm: true }),
  cleanupSummary: (scanId?: number) => req<T.CleanupSummary>(`/api/cleanup/summary${scanId ? `?scan_id=${scanId}` : ""}`),
  cleanupItems: (kind: T.CleanupKind, limit: number, offset: number, q?: string, sort = "size") =>
    req<T.CleanupList>(`/api/cleanup/items?kind=${kind}&limit=${limit}&offset=${offset}&sort=${sort}${q ? `&q=${encodeURIComponent(q)}` : ""}`),
  cleanupPreview: (b: T.CleanupRequest) => post<T.CleanupPreview>("/api/cleanup/preview", b),
  cleanupConfirm: (b: T.CleanupRequest) => post<T.CleanupConfirmOut>("/api/cleanup/confirm", { ...b, confirm: true }),
  emptyFoldersPreview: (b: T.CleanupRequest) => post<T.EmptyFolderPreview>("/api/cleanup/empty-folders/preview", b),
  emptyFoldersDelete: (b: T.CleanupRequest) => post<T.EmptyFolderDeleteOut>("/api/cleanup/empty-folders/delete", { ...b, confirm: true }),
  uploadLimits: () => req<T.UploadLimits>("/api/uploads/limits"),
  createUploadBatch: () => post<T.UploadBatch>("/api/uploads/batches", {}),
  libraryFolders: () => req<{ items: T.LibraryFolder[] }>("/api/library/folders"),
  libraryAuthorize: (path: string) => post<T.LibraryFolder>("/api/library/folders", { path, authorize: true }),
  libraryForget: (id: number) => req<{ removed: number }>(`/api/library/folders/${id}`, { method: "DELETE" }),
  libraryIndex: (folderIds?: number[]) => post<T.LibraryJob>("/api/library/index", folderIds ? { folder_ids: folderIds } : {}),
  libraryCancel: () => post<{ status: string }>("/api/library/index/cancel", {}),
  libraryStatus: () => req<T.LibraryJob>("/api/library/status"),
  libraryMatches: (id: number, limit = 20, offset = 0) => req<T.LibraryMatches>(`/api/library/folders/${id}/matches?limit=${limit}&offset=${offset}`),
  libraryCheckUpload: (batchId: string) => req<T.LibraryCheck>("/api/library/check-upload", { method: "POST", body: JSON.stringify({ batch_id: batchId }) }, 600000),
  settings: () => req<T.Settings>("/api/settings"),
  saveSettings: (b: Partial<T.Settings>) => req<T.Settings>("/api/settings", { method: "PUT", body: JSON.stringify(b) }),
  localInfo: () => req<T.LocalInfo>("/api/local/info"),
  siblingFolders: (path: string) => req<T.SiblingList>(`/api/local/siblings?path=${encodeURIComponent(path)}`),
  pickFolder: () => post<{ path: string | null }>("/api/local/pick-folder", {}),
  analyticsOverview: (scanId?: number) => req<T.AnalyticsOverview>(`/api/analytics/overview${scanId ? `?scan_id=${scanId}` : ""}`),
  analyticsFileTypes: (scanId?: number, limit = 12) => req<T.FileTypes>(`/api/analytics/file-types?limit=${limit}${scanId ? `&scan_id=${scanId}` : ""}`),
  analyticsHistory: (limit = 30) => req<{ items: T.HistoryPoint[] }>(`/api/analytics/history?limit=${limit}`),
  similarityRuns: (scanId?: number, limit = 10) => req<{ total: number; items: T.SimilarityRun[] }>(`/api/similarity?limit=${limit}${scanId ? `&scan_id=${scanId}` : ""}`),
  similarityRun: (id: number) => req<T.SimilarityRun>(`/api/similarity/${id}`),
  startSimilarity: (scanId: number, threshold: number) => post<T.SimilarityRun>("/api/similarity", { scan_id: scanId, threshold }),
  cancelSimilarity: (id: number) => post<{ run_id: number; status: string }>(`/api/similarity/${id}/cancel`, {}),
  similarityGroups: (id: number, limit: number, offset: number, q?: string, minScore = 0) =>
    req<T.SimilarityGroupList>(`/api/similarity/${id}/groups?limit=${limit}&offset=${offset}&min_score=${minScore}${q ? `&q=${encodeURIComponent(q)}` : ""}`),
  similaritySkipped: (id: number) => req<{ file_path: string; reason: string }[]>(`/api/similarity/${id}/skipped`),
  compareDocs: (groupId: number, a: number, b: number) => req<T.SimilarityComparison>(`/api/similarity/groups/${groupId}/compare?file_a=${a}&file_b=${b}`),
  clearHistory: () => req<{ deleted_scans: number }>("/api/history?confirm=true", { method: "DELETE" }),
};
