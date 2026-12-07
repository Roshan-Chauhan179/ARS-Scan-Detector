# ARS Scan Detector audit report (Phase 1 and 2)

Basis: the project as present in the working session. No separate ZIP upload was found, so the "initial findings"
in the brief were checked against this code. Nothing here has been run on Windows.

## Verified findings
| Initial finding | Result |
|---|---|
| "38 backend tests passed" | 38 test functions existed (12 engine, 26 API). Only the 12 engine tests had ever been run, with a stand-in runner. The 26 API tests were never executed. "Passed" was not verified. |
| Zero-byte files excluded from hashing | TRUE. `scanner.py` filtered `size > 0`, and a test asserted that behavior. FIXED. |
| Request size relied on Content-Length | TRUE. Chunked or lying requests bypassed the limit. FIXED with a streaming byte counter. |
| React frontend / package.json / App.tsx missing | TRUE. Only `tokens.css` and `useTheme.tsx` exist. |
| Local Windows agent missing | TRUE. |
| Similar document analysis missing | TRUE. |
| Recycle Bin unverified on Windows | TRUE. Tests use a fake trash that moves files. |
| Privacy, terms, deployment docs incomplete | TRUE. No policy pages, architecture doc, LICENSE or Docker files. |

## Existing features (written, mostly unexecuted)
Exact duplicate scanner, safe-deletion service, 8-table SQLAlchemy models, Alembic 0001, FastAPI endpoints for health,
dashboard, scans (create/list/get/cancel/errors/SSE progress), duplicates, deletion (preview/confirm/history), settings, history clear.

## Missing
Frontend, local agent, `/api/analytics/overview`, `/api/analytics/file-types`, similarity module, Pandas/NumPy analytics,
privacy/terms pages, architecture and user guide, LICENSE, Docker, rate limiting, live duplicate count during scans,
Windows Recycle Bin and locked-file tests, security review.

## Changes in this phase
1. Empty files are now exact duplicates (all empty files share one SHA-256). A single empty file is not a duplicate.
   The old test `test_empty_folder_and_empty_files` encoded the bug; it was replaced by three tests, not deleted.
2. `app/utils/body_limit.py`: ASGI middleware that counts received bytes, rejects invalid, negative and oversize
   Content-Length (400/413), and stops chunked or understated bodies at the limit. `main.py` no longer parses Content-Length itself.

## Test status
| Suite | Result | Runner |
|---|---|---|
| test_engine.py (14) | 14 passed | stand-in runner, not pytest |
| test_body_limit.py (7) | 7 passed | stand-in runner, not pytest |
| test_api.py (26) | NOT RUN | needs fastapi, sqlalchemy, httpx |
Real pytest has never run in this project. Do not treat any result as verified on Windows.

## Known risks not yet addressed
- Deletion commit failure after files are trashed loses the deletion records.
- BodyLimit with Starlette's request handling is untested against real FastAPI.
- The scan root is the only deletion scope; multi-root scans are not supported.

## Recommended order
Run `pytest -v` on Windows and fix failures; analytics endpoints; local agent; frontend; similarity module; legal/docs; Windows Recycle Bin tests; security review.
