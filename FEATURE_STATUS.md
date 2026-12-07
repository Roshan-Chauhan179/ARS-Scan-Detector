# Feature status

Updated 2026-11-28. Evidence = what was actually executed in this session (Linux container; PyPI and npm unreachable; **no Windows**).
Classes: **Verified** (ran and passed) · **Untested** (code exists, never executed) · **Partial** · **Missing** · **Blocked**

## Rename to ARS Scan Detector
See `CHANGELOG.md`. Executed checks are listed in `TEST_REPORT.md` (section "Rebrand check"). The Windows build, installer icon and responsive layout of the new sidebar were **not** run or viewed.

## Empty-folder deletion update
| Item | Class |
|---|---|
| Core removal + all safety checks (`core/empty_dirs.py`) | Verified on real temp folders: `tests/test_empty_dirs.py`, 31 tests pass (the chmod test skips as root, passes as non-root) |
| API endpoints, DB records, source-guard exception | **Untested here**: `tests/test_empty_folders_api.py` written; FastAPI/SQLAlchemy unavailable |
| `pages/EmptyFolders.tsx` | Syntax-checked only; never typechecked, built or rendered |

## Exact-duplicate update (latest session)
| Item | Class |
|---|---|
| Exact SHA-256 matching, file+folder targets, sibling listing helper, path/permission validation, survivor check before delete (engine) | Verified: `tests/test_exact_duplicates.py` 41 tests (all pass; the chmod permission test passes when run as a non-root user, skips as root) |
| `POST /api/scans` `files`, `GET /api/local/siblings`, repeated-scan pruning, survivor refusal over HTTP | **Untested**: `tests/test_exact_api.py` written, never run (FastAPI/SQLAlchemy not installable here) |
| Scan page files + sibling picker, Duplicates page labels/icons | Syntax-checked only; **never typechecked, built or rendered** (npm unreachable, no React types offline) |

## Backend
| Feature | Class | Evidence / note |
|---|---|---|
| SHA-256 duplicate scanner, size prefilter, empty files, modified-during-scan | Verified (Linux) | 14 engine tests |
| Multi-folder core (roots de-duplicated, nested roots scanned once, cross-folder duplicates) | Verified | `test_multiroot.py`, 8 tests |
| Per-extension statistics over all scanned files | Verified (core) | `test_multiroot.py`; DB persistence untested |
| Symlink and Windows junction skipping | Verified for symlinks; junction **simulated** | not tested on NTFS |
| Deletion service (scope over several roots, keep-copy, last-copy, re-hash) | Verified with fake trash | real Recycle Bin untested |
| Request body limit | Verified | 7 tests |
| Similarity engine (TXT/MD/CSV/LOG/PDF/DOCX, TF-IDF, cosine, grouping, exact-duplicate exclusion, compare) | Verified (Linux) | `test_similarity.py`, 21 tests (20 passed, 1 skipped as root) |
| Local agent helpers (data dir, ports, drives, environment, health check, static path safety) | Verified | `test_local_agent.py`, 9 tests |
| Similarity persistence (migration 0003, models, background runner, API) | **Untested** | needs fastapi/sqlalchemy; `test_api_v2.py` written, not run |
| Multi-folder scan API + deletion scope across roots, migration 0002 | **Untested** | same |
| Analytics API (`overview`, `file-types`, `history`) and dashboard additions | **Untested** | same |
| Static UI serving, folder-dialog endpoint | **Untested** | path logic verified; routes not run |
| Existing scans/duplicates/deletion/settings/SSE API, Alembic 0001 | Untested | 26 tests exist, never executed |
| Large file / junk file / empty folder detection (core + scanner) | Verified (Linux) | `tests/test_cleanup.py`, 29 tests (28 passed, 1 skipped as root); found and fixed 1 real bug (root holding only empty folders) |
| Cleanup persistence, API (summary, items, preview, confirm), migration 0004, dashboard counts | **Untested** | `tests/test_cleanup_api.py` written, never run: FastAPI/SQLAlchemy not installable in the build container |
| Upload staging API (limits, batches, raw-body PUT), per-path body limit, filename policy | Policy + body limit Verified; API **Untested** | `tests/test_uploads.py` (policy 28 tests run; API tests written, not run here) |
| Cross-folder duplicate index (authorize, incremental SHA-256 index, matching, uploaded-file check) core | Verified (Linux) | `tests/test_library.py`, 22 tests |
| Cross-folder `/api/library/*` handlers | Smoke-tested via a minimal FastAPI stub only (authorize refused without consent, index job, matches, upload check, staging excluded); **real HTTP tests not run** | `tests/test_library_api.py` written, never run (fastapi/sqlalchemy unavailable); migration 0005 never run |
| Cross-folder panel on Duplicate Results page | Written; syntax-checked only; **never typechecked, built or rendered** | |
| Pause scan, rate limiting | Missing | |

## Frontend (never installed, typechecked, built or rendered)
| Item | Class |
|---|---|
| shadcn/ui integration (21 components, token bridge, dark variant) | Written; Untested |
| Drag & drop UploadZone on Scan page | Written; validation logic tested (5 tests via a shim, not vitest); **never rendered, no browser test** |
| Large Files, Junk Files, Empty Folders pages; dashboard tiles; refresh buttons | Written; Untested (loose type probe found no errors in new code; no real typecheck/build/render) |
| Dashboard (stats, activity chart, storage by type, recent activity), Scan (multi-folder, dialog, toasts), Duplicates, Similar Documents, Analytics, History, Settings, Help/About/Privacy/Terms | Written; Untested |
| API client + types | Verified: `tsc --strict` clean, 6 tests passed (shim) |
| Format helpers | Verified: 2 tests passed (shim) |
| Type check of all files against hand-written stubs | Passed (found and fixed 1 real error); not a real typecheck |
| `npm install`, `npm run typecheck`, `npm run build`, vitest | **Blocked**: npm registry unreachable (DNS) |
| Responsive/dark-mode/accessibility check | Not performed |

## Platform and release
| Item | Class |
|---|---|
| Local agent (`smartscan_agent.py`) end to end | Untested |
| PyInstaller spec, build script, Inno Setup script | Written; never run (Blocked: needs Windows + packages) |
| Windows compatibility | **Unverified** |
| PRIVACY, TERMS (draft), SECURITY, INSTALLATION, USER_GUIDE, DEVELOPMENT, API docs, license research | Written (Terms/Privacy need owner and legal review) |
| LICENSE | Blocked: owner decision |
| Lock files (`package-lock.json`, pinned Python) | Missing: need network |
| GitHub readiness | Not ready for release; nothing committed or pushed |
