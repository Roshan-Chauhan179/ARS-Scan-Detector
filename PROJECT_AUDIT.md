# ARS Scan Detector: Project Audit

Audit date: 2026-11-28. Basis: the code in this repository (commit `c19514b`, branch `main`), read directly.
Earlier audit documents were NOT used as evidence. This file replaces the previous `PROJECT_AUDIT.md`.

## 1. Environment used for this audit

| Item | Value |
|---|---|
| OS | Linux (cloud container). **Not Windows.** |
| Python / Node | 3.13.18 / 22.23.5 |
| Installed | pytest 9.1.1, pydantic 2.13.5, uvicorn, scikit-learn 1.9.1, numpy, pandas, python-docx, pypdf |
| Missing and not installable here | fastapi, sqlalchemy, alembic, send2trash, httpx (pip/npm installs are blocked: no network) |
| Consequence | The 26 API tests, the Alembic migration, the whole frontend (install, typecheck, build, vitest) and all GitHub research could not be run or fetched in this session. |

## 2. Repository facts

- Git: branch `main`, 6 commits, clean tree. Only remote is a local bundle file (`origin` = the `.bundle`), **no GitHub remote is configured**.
- The delivered zip and the git bundle contain identical source.
- `.gitignore` covers venvs, `.env*`, `*.db`, `node_modules`, `dist`, `*.zip`. It also ignores `*.zip` globally.
- Secrets scan of tracked files: no keys or tokens found; `.env.example` holds placeholders only.
- Missing: `LICENSE`, `package-lock.json`, pinned Python lock file, `PRIVACY.md`, `TERMS.md`, `INSTALLATION.md`, `USER_GUIDE.md`, `DEVELOPMENT.md`, `TEST_REPORT.md`, `DEVELOPMENT_PLAN.md`.

## 3. Architecture (as implemented)

**Backend** (`backend/app`): FastAPI app factory (`main.py`), routers `scans`, `duplicates`, `deletion`, `system`; core logic in `core/scanner.py` and `core/deletion.py`; `services/scan_manager.py` runs scans in a 2-worker thread pool and persists results; SQLAlchemy 2 models (8 tables) with Alembic `0001_initial`; middleware: Host allow-list, Origin allow-list, optional token, streaming body limit.

**Frontend** (`frontend/src`): React 18 + TS + Vite 5 + Tailwind 4, React Router, TanStack Query, Recharts, lucide-react. Eight page files, hand-written UI primitives in `components/ui.tsx`, CSS-variable tokens, theme hook (light/dark/system).

## 4. Findings

### Verified by running (this session)
- `tests/test_engine.py` + `tests/test_body_limit.py`: **21 passed** with real pytest 9.1.1 (run with `--noconftest`, because `conftest.py` imports fastapi). Linux only.

### Code-read findings (not executed)
1. **Analytics gap (architectural).** The `files` table stores *only files that are in a duplicate group*. Total file count is kept as a single integer per scan. Therefore "file-type distribution", "storage distribution" and "storage used" across *all* scanned files cannot be computed from the database. Today's dashboard chart shows duplicates only. Fixing this needs either a schema change (store per-file metadata or per-extension aggregates per scan) or a scan-time aggregate table. **Decision needed from owner.**
2. **Single scan root.** `POST /api/scans` takes one `root_folder`; the UI request for "select folders" (plural) is not supported. The root is also the deletion scope.
3. **No pause.** Only cancel exists. Pause is not implemented and is not safe to fake.
4. **Windows junctions.** Scanner skips `os.path.islink` entries. NTFS junctions are not symlinks to Python's `islink`; `os.walk` may traverse them. Unverified on Windows, possible loop/scope-escape risk.
5. **Long paths / reserved names.** No `\\?\` handling; DB path column is 2048 chars. Unverified.
6. **Deletion durability.** If the DB commit fails after files were moved to the Recycle Bin, deletion records are lost (already noted in `SECURITY.md`). Not fixed.
7. **SSE holds a DB session** (`Depends(get_db)`) open for the whole stream. Works, but wasteful; low severity.
8. **Settings page** covers theme, default recursion, default extensions, excluded folders. No "database settings" exist in the backend, and none should be invented. Settings do not currently feed the Scan page defaults (not verified, frontend never ran).
9. **Similarity**: no code existed at audit start; Similar Documents page is an honest placeholder.
10. **Dashboard**: no scan-activity chart over time and no "recent activity" feed beyond recent scans.
11. **CI** targets Python 3.11/3.12; local interpreter is 3.13. Frontend job uses `npm install` (no lockfile).
12. `README.md` and old docs say things like "DONE (Linux, stand-in runner)" for earlier work; those claims were superseded by this audit.

### Security controls: present in code, not integration-tested
Host/Origin allow-lists, optional token, body limit (unit-tested, 7 tests), id-based deletion (client paths never accepted), keep-copy and last-copy protection, SHA-256 re-check before delete, Recycle-Bin-only deletion, protected system folders, drive roots refused, sanitized errors.

## 5. Status summary

See `FEATURE_STATUS.md` for the per-feature table and `DEVELOPMENT_PLAN.md` for the ordered plan and the decisions needed.

## 6. Update, later on 2026-11-28 (implementation pass)

Findings 2 (single scan root), 4 (Windows junctions, simulated test only), 9 (similarity) and 10 (dashboard activity) were addressed in code; the analytics
gap (finding 1) was addressed with `scan_extension_stats` (migration 0002). Findings 5, 6, 7 and 8 remain open. The API-level parts are written but not executed
(see `TEST_REPORT.md`). Nothing was run on Windows.
