# ARS Scan Detector: security audit and failing-test fix

Scope: backend (`backend/app`), local agent, frontend source, CI and dependency manifests, as found in the repository.
Method: manual code review plus executed tests where the environment allowed it.

> **Read this first: what could and could not be run.** The audit environment had no internet. `pytest`, FastAPI, SQLAlchemy,
> `npm` and the frontend dependencies could not be installed. Therefore: the full backend suite (209 tests), the 36 cross-folder
> API tests, the frontend tests and `npm run build` were **not run** by the author of this report. What *was* run is listed under
> "Test evidence". **This report does not claim the application is secure.** It lists what was verified, what was fixed, and what is untested.

## 1. The failing test

`tests/test_api.py::test_no_permanent_delete_calls_in_app_source` (identified by reproducing its exact regex over the real source;
the traceback itself could not be produced without pytest).

- **Cause:** `app/api/uploads.py` line 83 called `os.unlink(tmp)` to remove the half-written `.part-<hex>` temp file after a failed upload.
  The test forbids *any* `os.unlink`/`os.remove`/`rmdir`/`rmtree`/`.unlink(` in application code, because the product promise is that files
  are only ever moved to the Recycle Bin after confirmation.
- **Classification:** not a vulnerability and not a wrong test. `tmp` was always a name the app generated itself (`.part-` + `uuid4().hex`) inside a
  batch folder validated by a strict id pattern, so it could not point at a user file. The code was correct but unguarded and unaudited: the
  deletion call sat inline, protected only by convention. Temporary-file cleanup is legitimate and the upload tests require it
  ("failed uploads must leave nothing behind").
- **Fix (security test kept, made stricter, not disabled):**
  - `app/utils/uploads.py`: new `discard_partial(directory, name)`, the single place that removes a file. It refuses unless the name is exactly
    `.part-` + 32 lowercase hex characters (no separators, no `..`, no user-chosen names), the directory is a real non-symlink directory, and the
    target is a plain regular file found with `lstat` (symlinks are never followed or removed). It never raises.
  - `app/api/uploads.py`: uses `pol.new_part_name()` and `pol.discard_partial(...)` instead of inline `os.unlink`.
  - `tests/test_api.py`: the regex test now allows deletion in exactly one place (inside `discard_partial`, exactly one call, via AST) and still fails
    for a deletion call anywhere else, a second call in the same file, or `from os import remove`. Checked with six injected violations: all caught.

## 2. Findings

### Critical
None found in the code reviewed.

### High
None found in the code reviewed.

### Medium
| # | Finding | Status |
|---|---|---|
| M1 | **DOCX decompression bomb.** `.docx` is a ZIP; similarity analysis passed it to python-docx, which loads every part into memory. A file under the 25 MB size cap could expand to gigabytes. | **Fixed** in `core/similarity.py` (`check_zip_limits`): max 2,000 entries, 50 MB per part, 150 MB total, 200:1 ratio for parts over 1 MB, checked on declared sizes before anything is opened (zipfile never returns more than a part declares). Tests run and mutation-checked. |
| M2 | **No authentication by default.** Any process or user on the same machine can call the API (start scans, authorize folders, move previously scanned duplicates to the Recycle Bin). Mitigations in place: loopback-only bind, Host allow-list, Origin check, explicit confirm flags, scope and hash re-checks. `SMARTSCAN_API_TOKEN` exists but the bundled UI cannot send it (and `EventSource` cannot set headers). | **Remaining.** Fix needs a per-launch token issued by the agent and handled by the UI and the progress stream: an architectural change, not made here. |
| M3 | **Uploaded copies are kept indefinitely** in `%LOCALAPPDATA%\SmartScanAI\uploads`. Privacy and disk-growth issue: copies of the user's files persist after the scan. Originals are untouched. | **Remaining.** Needs a retention decision and new recursive-delete code, which the "no deletion" policy test deliberately blocks; should be added with its own allow-list entry and tests. |
| M4 | **Dependencies unpinned and unaudited.** `requirements.txt` uses `>=`; there is no `package-lock.json`; CI runs `npm install`, not `npm ci`. No vulnerability scan could be run. PDF parsing (`pypdf`) bomb resistance depends on the installed version. | **Remaining / untested.** Run `pip-audit`, `npm audit`, commit a lockfile, pin versions, switch CI to `npm ci`. |

### Low
| # | Finding | Status |
|---|---|---|
| L1 | No framing protection: another web page could embed the UI and try to trick a click on a confirm button (Origin/Host checks do not stop framing). | **Fixed** in `main.py`: `X-Frame-Options: DENY`, `Content-Security-Policy: frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, on every response including errors. Test written (needs FastAPI to run). |
| L2 | API responses (containing file paths) had no cache directive. | **Fixed:** `Cache-Control: no-store` on `/api/*` unless the route sets its own. |
| L3 | Batch-id pattern used `$`, which also matches before a trailing newline (`<hex>\n`). Not exploitable (it ended in a 404) but sloppy. | **Fixed** (`\Z`). Test run and mutation-checked. |
| L4 | Upload failure log line included the OS error text with the workspace path. | **Fixed:** logs `strerror`/exception name only. |
| L5 | Concurrent uploads to the same batch can race on the file-count/total-size checks and, for identical names, on `os.replace`. The UI uploads sequentially. | Remaining (low impact: app-owned staging copies). |
| L6 | `POST /api/uploads/batches` has no cap on batch count. | Remaining (needs local access; ties to M3). |
| L7 | Upload block-list is short (`.exe .dll .msi .bat .cmd .com .scr .ps1 .vbs .jar .lnk .sys`); `.js .hta .reg` etc. are accepted. | Accepted by design: staged files are only hashed and never executed; widening would block legitimate duplicate-finding. |
| L8 | `log.exception` on database errors can write SQL parameters (paths) to the local, size-rotated log (1 MB x 3). | Remaining. |
| L9 | Small time gap between the SHA-256 re-check and the move to the Recycle Bin. | Inherent; mitigated by scope check after `realpath`, link refusal and keep-copy protection. |

## 3. Areas reviewed with no defect found (evidence level stated)

| Area | Result | Evidence |
|---|---|---|
| SQL injection | No string-built SQL. All raw SQL uses `?` placeholders; the rest is SQLAlchemy ORM; `LIKE` search escapes wildcards. | Code review (grep of every execution site). |
| Path traversal, uploads | File names reduced to a final component; illegal and reserved Windows names rejected; batch ids strictly validated; batch dir checked to be a direct child of the workspace. | Code review; existing tests; new tests run for the policy layer. API tests not run here. |
| Path traversal, static UI | Resolved path must stay inside the build folder; `..`, `\`, NUL, absolute paths all return nothing. | New test run (7 hostile inputs). |
| Unauthorized folder access | Every scan/authorize path goes through `validate_scan_root`: absolute, existing, not a drive root, not a Windows/system folder, readable. Library authorization needs `authorize: true`. | Code review. |
| File deletion safety | Server-resolves ids to paths (client paths never accepted); scope check on the real path; keep copy protected; whole-group deletion refused; links refused; SHA-256 re-checked; Recycle Bin only (`send2trash`); explicit `confirm`. | Code review; existing tests (not run here). |
| Cross-folder scanning | Folders scanned only after authorization; staging and data folders excluded from the index; symlinks/junctions skipped; no endpoint deletes or modifies user files. | Code review; `test_library` 22 tests run under a stand-in runner. |
| CORS / TrustedHost | Exact origin list, no credentials, no wildcard; Host allow-list (`localhost`, `127.0.0.1`) blocks DNS rebinding; unknown `Origin` rejected with 403. | Code review; existing tests (not run here). |
| Token handling | Constant-time comparison. The frontend stores and sends no token, so none is exposed in the bundle or storage. | Code review. |
| Sensitive data in responses | Validation errors never echo input; unhandled errors return a generic message; database errors are generic. | Code review; existing tests (not run here). |
| Frontend | No `dangerouslySetInnerHTML`/`eval`; the only `innerHTML` is a static string (message set via `textContent`); only `localStorage` use is the theme. | Code review. |
| ZIP uploads | The app never extracts archives; a `.zip` is stored and hashed only. | Code review. |

## 4. Test evidence

| Check | Result |
|---|---|
| Original failing assertion reproduced | Fails before the fix (one hit: `uploads.py:83`); passes after, on the real source. |
| Deletion guard negative controls | 6 of 6 injected violations caught. |
| New stdlib security tests (`tests/test_security_hardening.py`, 19 tests, unittest) | **19 passed.** |
| Mutation checks (revert each fix, test must fail) | 4 of 4 mutants caught. |
| Existing tests that do not need the web stack, run with a throwaway pytest stand-in (not pytest): `test_similarity`, `test_library`, `test_cleanup`, `test_engine`, `test_local_agent`, `test_body_limit`, `test_environment_tool`, `test_branding`, and the policy part of `test_uploads` | **138 passed, 0 failed.** |
| Python syntax of all files (`compileall`) | Passed. |
| **Full backend suite under pytest (209 + new)** | **NOT RUN** (pytest, FastAPI, SQLAlchemy not installable offline). |
| **36 cross-folder tests under pytest** | **NOT RUN as a set.** The core part (`test_library`, 22) ran under the stand-in. API part (`test_library_api`) not run. |
| New API tests (`test_security_api.py`, 4 added to `test_uploads.py`) | Written, **not run**. |
| **Frontend tests / `npm run build`** | **NOT RUN** (npm cannot reach the registry; no `node_modules`). Nothing in the frontend was changed in this task. |
| Dependency vulnerability scan | **NOT RUN.** |

## 5. Must be run by you

```powershell
cd backend;  pip install -r requirements.txt;  python -m pytest -v
python -m pytest tests/test_library.py tests/test_library_api.py -v     # cross-folder
cd ..\frontend; npm install; npm run typecheck; npm test; npm run build
pip install pip-audit; pip-audit -r ..\backend\requirements.txt; npm audit
```
Expected: the previously failing test passes; anything that fails now is a real result this report could not observe.
Not covered by any test: Windows-specific behaviour (junctions, Recycle Bin, long paths), real browsers and devices, the packaged `.exe`,
and the behaviour of the installed versions of python-docx, pypdf and Starlette.
