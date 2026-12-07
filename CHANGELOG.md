# Changelog

## Unreleased: Empty Folders deletion
- NEW: real deletion of completely empty folders. `core/empty_dirs.py` (pure stdlib) re-checks each folder immediately before removal and removes exactly one folder with a single atomic empty-directory removal, so the OS itself refuses if anything appeared in the meantime. Never deletes files, never recursive, never a parent, scan root, drive root or system folder; links and Windows reparse points are skipped; path traversal and out-of-scope paths are refused; folders holding even one subfolder are skipped.
- NEW API: `POST /api/cleanup/empty-folders/preview` (read-only) and `POST /api/cleanup/empty-folders/delete` (needs `confirm: true`). Folders are resolved from stored scan items by id; client paths are never accepted. Per-folder results: `deleted` / `skipped` / `failed` with a reason that carries no filesystem path. Recorded in deletion history as `empty_folder_deleted`.
- UI: new `pages/EmptyFolders.tsx` (Select All across all pages, Deselect All, per-folder checkboxes, counts, status, Delete Selected, Refresh, "Confirm Empty Folder Deletion" modal, result summary, automatic refresh). The existing Large/Junk pages and the Recycle Bin flow are unchanged.
- The "no permanent deletion" source guard (`test_no_permanent_delete_calls_in_app_source`) now allows exactly one deletion call, inside `remove_empty_dir`.
- Tests: `tests/test_empty_dirs.py` (31, run), `tests/test_empty_folders_api.py` (written, not run here).

## Unreleased: 100% exact duplicates, file targets, siblings, safer deletion
- Exact-match rule documented in `core/scanner.py`: same size + same full-file SHA-256 (chunked) = duplicate; anything else is not. No similarity, perceptual hashing or caching of hashes (a cache could report a stale match). Names, extensions and folders are never compared.
- NEW: individual files are valid scan targets, mixed freely with folders (`files` on `POST /api/scans`, `check_scan_file`). A file's deletion scope is exactly that file. Bad paths return clear 400/403 messages ("Permission denied: ...").
- NEW: optional "Sibling folders" helper (`GET /api/local/siblings`, `components/SiblingPicker.tsx`): asks permission, then lists folder names only; the user ticks folders; each is re-validated at scan start. Drive roots, system folders and unreadable folders are refused or shown as unavailable.
- Safer deletion: before moving a file, at least one OTHER copy of the group must still exist on disk with the original size and SHA-256; otherwise the move is refused ("no other identical copy is verified to still exist"). Existing guards (keep copy, every copy, scope, re-hash, Recycle Bin only) unchanged.
- Repeated scans: when a scan completes, older completed scans over exactly the same targets lose their per-file/per-group rows (`prune_superseded`); scan history rows and deletion records are kept. No migration.
- Results UI: "EXACT DUPLICATE" label, identical-copy count, full SHA-256, file-type icon, folder name, full path, size per copy; confirmation dialog explains last-copy protection.
- Tests: `tests/test_exact_duplicates.py` (engine, runs without FastAPI), `tests/test_exact_api.py` (API; needs FastAPI), `src/utils/files.test.ts`.

## Unreleased: security hardening
- One-click development start: `START.bat` / `STOP.bat` and `launcher/ars_launcher.py` (checks environment and ports, migrates only when needed with a database backup, starts backend and frontend, opens the browser). No application code changed.
- Fixed: `test_no_permanent_delete_calls_in_app_source` failed because upload cleanup called `os.unlink` inline. Cleanup now goes through one guarded helper (`discard_partial`); the test allows exactly that and still rejects every other deletion call.
- Security: DOCX decompression-bomb limits before similarity analysis; anti-framing and no-store response headers; stricter batch-id pattern; no path in upload failure log. See `SECURITY_AUDIT.md`.

## Cross-folder duplicate detection (this session)
- NEW: authorize folders (r.s, r.a, Downloads, ...), keep a persistent local SHA-256 index of them, and show files whose exact content also exists in another authorized folder, whatever the file or folder names. Shown at the top of **Duplicate Results** (`components/CrossFolderPanel.tsx`) with both paths, names, size, type and copy count, e.g. "Duplicate Found: Same photo exists in another folder r.a."
- Individually chosen files or a browser-picked folder are staged through the existing upload API and compared with the index (not added to it).
- Incremental: later runs hash only new/changed files (size + mtime), so the index persists across sessions and restarts. Stale matches (file removed or changed since indexing) are not reported.
- Files are only read. No endpoint deletes, moves or modifies them; removing a folder from the list deletes index rows only. Only paths, names, sizes and hashes are stored locally; contents never are. The app's own data/upload folders are excluded from indexing.
- New tables `library_folders`, `library_files` (migration 0005, DDL shared with `app/core/library.py`). New API: `/api/library/*`. Existing scan, duplicate, deletion, similarity, cleanup and upload code is unchanged (`main.py` only registers the router and exposes the engine).

## Drag & drop upload and backend test fixes (this session)
- NEW: drag-and-drop / click-to-browse upload on the Scan page (`components/UploadZone.tsx`). Files are staged as COPIES in the ARS workspace (`<data dir>/uploads/<batch>`, override with `SMARTSCAN_UPLOAD_DIR`) and scanned with the existing `POST /api/scans`, so exact-duplicate, large/junk/empty and similarity detection are unchanged. Originals are never touched.
- NEW API (no existing upload endpoint existed): `GET /api/uploads/limits`, `POST /api/uploads/batches`, `PUT /api/uploads/batches/{id}/files?name=` (raw body, no new dependency). Limits: 200 MB per file (`SMARTSCAN_MAX_UPLOAD_MB`), 200 files, 2 GB per batch; programs/scripts (.exe .dll .msi .bat .cmd .com .scr .ps1 .vbs .jar .lnk .sys) refused; names sanitised, never overwritten. The API token and origin checks apply as for every route.
- `BodyLimit` accepts per-path limits (uploads only); all other routes keep the 1 MB limit.
- FIX: corrupt DOCX is detected with the standard library before lxml is loaded; a blocked lxml/python-docx now reports "support is unavailable ... may be blocked by Windows Application Control" instead of "not installed".
- FIX: tests no longer fail where Windows forbids creating symlinks (WinError 1314); the link logic is exercised through the same `is_link` hook.
- FIX: a similarity run can no longer stay "running" if its worker ends abnormally; the library load time is logged.

## Cleanup detectors and environment guidance (this session)
- NEW: large-file, junk/temporary-file and empty-folder detection during every scan (`app/core/cleanup.py`), stored in `cleanup_items` (migration 0004).
- NEW API: `GET /api/cleanup/summary`, `GET /api/cleanup/items`, `POST /api/cleanup/preview`, `POST /api/cleanup/confirm`. `POST /api/scans` accepts `large_file_mb`.
- NEW pages: Large Files, Junk Files, Empty Folders (search, sort, paging, refresh, preview and confirm). Dashboard tiles, scan-page threshold, refresh buttons on Dashboard and Duplicates.
- FIX: removing a duplicate group's suggested-keep copy through any path re-assigns a keep copy so groups stay protected.
- FIX: a missing/outdated database now returns an actionable message instead of "Database error".
- `tools/check_environment.py` warns on Python newer than 3.13 and checks the `cleanup_items` table. See `WINDOWS_PYTHON313_SETUP.md`.
## Unreleased
- Backend now starts even when numpy/scikit-learn cannot be loaded (similarity features report "unavailable"); `requirements.txt` pins SQLAlchemy below 2.1; new `backend/tools/check_environment.py`; removed the no-op `future=True` engine argument.
- Frontend explains a bare HTTP 5xx (no JSON body) instead of showing only the status text; test added.
- Renamed the product from SmartScan AI to ARS Scan Detector (UI, page title, API title, docs, executable and installer names). New ARS logo and favicon. Internal identifiers, environment variables and the data folder are unchanged for compatibility.
- Multi-folder scans (nested folders scanned once), per-extension statistics, Windows junction skipping.
- Local similarity engine (TF-IDF, cosine) with persisted results, comparison view and API.
- Analytics endpoints and dashboard activity/storage charts.
- Local agent launcher, same-origin web UI serving, native folder dialog (opt-in), PyInstaller and Inno Setup scripts (unbuilt).
- Frontend rebuilt on copied shadcn/ui components (MIT), toasts, Similar Documents and Analytics pages.
- Migrations 0002 and 0003. Documentation set completed; licenses verified from LICENSE files.
- Earlier: exact duplicate scanner, safe deletion, FastAPI API with SSE, streaming request limit.
No release has been made. No installer has been built.
