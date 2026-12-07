import type { UploadLimits } from "../types/api";
import { formatBytes } from "./format";

/** The parts of a browser File that validation needs (lets this logic be unit-tested without a DOM). */
export interface FileLike { name: string; size: number; type: string; lastModified: number }
export interface Rejection { name: string; reason: string }

export const fileKey = (f: FileLike) => `${f.name}|${f.size}|${f.lastModified}`;
const extOf = (name: string) => { const i = name.lastIndexOf("."); return i > 0 ? name.slice(i).toLowerCase() : ""; };
export const typeLabel = (f: FileLike) => (extOf(f.name) ? extOf(f.name).slice(1).toUpperCase() : "FILE") + (f.type ? ` (${f.type})` : "");

/** Mirrors the backend rules (app/utils/uploads.py and /api/uploads/limits) so problems are explained before any upload.
 *  The backend validates again; this is a convenience, never the security check. */
export function validateSelection<T extends FileLike>(existing: T[], incoming: T[], limits: UploadLimits): { accepted: T[]; rejected: Rejection[] } {
  const accepted: T[] = [], rejected: Rejection[] = [];
  const seen = new Set(existing.map(fileKey));
  let count = existing.length, total = existing.reduce((a, f) => a + f.size, 0);
  for (const f of incoming) {
    const ext = extOf(f.name);
    let reason: string | null = null;
    if (limits.blocked_extensions.includes(ext)) reason = `${ext} files are not accepted for upload`;
    else if (f.size === 0) reason = "the file is empty";
    else if (f.size > limits.max_file_bytes) reason = `larger than the ${formatBytes(limits.max_file_bytes)} limit (${formatBytes(f.size)})`;
    else if (seen.has(fileKey(f))) reason = "already selected";
    else if (count >= limits.max_files) reason = `at most ${limits.max_files} files can be uploaded at once`;
    else if (total + f.size > limits.max_total_bytes) reason = `the total size would exceed ${formatBytes(limits.max_total_bytes)}`;
    if (reason) { rejected.push({ name: f.name, reason }); continue; }
    seen.add(fileKey(f)); count++; total += f.size; accepted.push(f);
  }
  return { accepted, rejected };
}
