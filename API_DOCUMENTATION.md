# ARS Scan Detector backend API (v0.1.0). UNVERIFIED against a running server: see TEST_REPORT.md

Base URL: `http://127.0.0.1:8000`. Local use only. All errors share one shape:
`{"error": {"code": 409, "message": "...", "details": [...]}}` (`details` appears on 422 only and never echoes submitted values).

Security: Host header must be localhost or 127.0.0.1; browser `Origin` must be in `SMARTSCAN_ALLOWED_ORIGINS`;
if `SMARTSCAN_API_TOKEN` is set, send `X-SmartScan-Token` on every call except `/api/health`; bodies over 1 MB are rejected.
Rate limiting is not implemented. Timestamps are naive UTC.

| Method and path | Purpose | Success | Errors |
|---|---|---|---|
| GET /api/health | Liveness | 200 `{"status":"ok"}` | |
| GET /api/dashboard/stats | Aggregates from the database, incl. `storage_by_type`, `scan_activity` (30 days), `recent_activity` | 200 | |
| POST /api/scans | Start a scan. Body: `root_folders` (list, up to 20) or legacy `root_folder`; every folder is validated and one bad folder rejects the request | 202 ScanOut (`root_folders`, `total_bytes`) | 400, 403, 422 |
| GET /api/scans?limit&offset&status | List scans | 200 `{total, items}` | |
| GET /api/scans/{id} | Scan detail | 200 | 404 |
| GET /api/scans/{id}/errors | Files skipped with reasons | 200 | 404 |
| POST /api/scans/{id}/cancel | Request cancellation | 202 `{scan_id, status:"cancelling"}` | 404, 409 |
| GET /api/scans/{id}/progress | Server-Sent Events | 200 stream | 404 |
| GET /api/duplicates?scan_id&extension&limit&offset | Groups, largest recoverable first; defaults to latest completed scan | 200 | 404 |
| GET /api/duplicates/{group_id} | Group with `exists_on_disk` per file | 200 | 404 |
| POST /api/deletion/preview | Validate selection, show totals | 200 | 403, 404, 409 |
| POST /api/deletion/confirm | Move to Recycle Bin (requires `confirm: true`) | 200 per-file results | 400, 403, 404, 409, 422 |
| GET /api/deletion/history?scan_id&limit&offset | Deletion records | 200 | |
| GET /api/settings, PUT /api/settings | Read, partially update | 200 | 422 |
| DELETE /api/history?confirm=true | Clear scan metadata only (never files) | 200 `{deleted_scans}` | 400, 409 |
| GET /api/analytics/overview?scan_id | Totals for a scan (default: latest completed) and lifetime figures | 200 (`has_data:false` when none) | 404 |
| GET /api/analytics/file-types?scan_id&limit | Storage by extension over ALL scanned files plus removable duplicate bytes; `available:false` for scans made before this feature | 200 | 404 |
| GET /api/analytics/history?limit | Completed scans, oldest first (files, bytes, groups, recoverable bytes, duration, files per second) | 200 | |
| POST /api/similarity | Start a local TF-IDF similarity run for a completed scan's folders `{scan_id, threshold 0.5-1.0}` | 202 run | 404, 409, 422 |
| GET /api/similarity?scan_id&limit&offset | List runs | 200 | |
| GET /api/similarity/{run_id} | Run status, counts, live `progress` while running | 200 | 404 |
| POST /api/similarity/{run_id}/cancel | Cancel a running analysis | 202 | 404, 409 |
| GET /api/similarity/{run_id}/groups?min_score&q&limit&offset | Stored groups with files and pair scores (0..1), search by name/path | 200 | 404 |
| GET /api/similarity/{run_id}/skipped | Documents not compared, with reasons | 200 | 404 |
| GET /api/similarity/groups/{group_id}/compare?file_a&file_b | Shared/unique terms and excerpts for two files of one group (ids, never paths) | 200 | 400, 404, 409 |
| GET /api/local/info | Platform, drives, whether the native folder dialog is enabled | 200 | |
| POST /api/local/pick-folder | Opens the native folder dialog on the machine running the backend (only when the local agent enabled it) | 200 `{path|null}` | 501 |

## Examples
```
POST /api/scans
{"root_folder": "C:\\Users\\Student\\Documents", "recursive": true, "extensions": ["pdf","docx"], "excluded_dirs": []}
-> 202 {"id": 1, "scan_name": "Documents", "scan_status": "running", "total_files": 0, ...}
```
SSE event while hashing (`percent` is null until hashing starts; discovery has no total):
```
event: progress
data: {"scan_id":1,"status":"running","phase":"hashing","files_discovered":812,"files_processed":40,"files_to_hash":120,"current_file":"C:\\...\\a.pdf","percent":33.3,"elapsed_seconds":4.2}
```
Duplicate group:
```
GET /api/duplicates/7 -> {"id":7,"scan_id":1,"sha256_hash":"...","file_size":4,"duplicate_count":2,"recoverable_bytes":4,
 "files":[{"file_id":10,"filename":"keep.txt","file_path":"...","extension":".txt","file_size":4,"sha256_hash":"...",
 "modified_at":"1970-01-01T00:16:40","suggested_keep":true,"exists_on_disk":true}, ...]}
```
Deletion (paths are never accepted from the client; only `file_ids` of the given scan):
```
POST /api/deletion/preview  {"scan_id":1,"file_ids":[11]} -> {"scan_id":1,"count":1,"total_bytes":4,"files":[...]}
POST /api/deletion/confirm  {"scan_id":1,"file_ids":[11],"confirm":true}
-> {"requested":1,"succeeded":1,"failed":0,"results":[{"file_id":11,"success":true,"message":"moved to Recycle Bin"}],"scan":{...}}
```
A failed file (locked, changed since scan) returns `success:false` with a reason; the response is still 200, the file is untouched, and a `failed` deletion record is stored.
Preview/confirm return 403 outside the scan root, 409 for the suggested keep copy, a selection removing every copy, or a scan that is not completed.

## Limits
Only files in duplicate groups are stored in `files`; totals for all files are kept per extension in `scan_extension_stats`. Similarity runs are limited to 5,000 documents and one running analysis at a time. `duplicate_files` means extra copies. Live duplicate counts during a scan are not reported (the scanner reports them at completion).

## Cross-folder duplicates (`/api/library`)
Local index of folders the user authorized. Only paths, names, sizes and SHA-256 hashes are stored; no endpoint changes or deletes user files.
- `GET /api/library/folders` · `POST /api/library/folders {path, authorize: true}` (400 unless `authorize` is true; same path rules as scans) · `DELETE /api/library/folders/{id}` (index rows only)
- `POST /api/library/index {folder_ids?}` → 202, background job (409 if running) · `POST /api/library/index/cancel` · `GET /api/library/status`
- `GET /api/library/folders/{id}/matches?limit&offset` → groups `{sha256, file_size, extension, kind, status, message, copies, source_files[], other_files[]}` for files that also exist in a different authorized folder
- `POST /api/library/check-upload {batch_id}` → same groups for files staged via `/api/uploads` (not added to the index)
