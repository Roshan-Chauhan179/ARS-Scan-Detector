# Test report

Date: 2026-11-28. Linux container, Python 3.13.18, pytest 9.1.1, Node 22.23.5, running as root. **No Windows.**
Installed: scikit-learn 1.9.1, numpy 2.5.3, pypdf 6.17.0, python-docx 1.2.0. **Not installable (no network):** fastapi, sqlalchemy, alembic, send2trash, httpx, all npm packages.

## Reported by the owner (not verified here)
The owner reports a backend run of **99 passed, 1 skipped** (matches the 100 test functions in `tests/`, i.e. including the 41 API tests this environment cannot import) and an `npm install` failure `EAI_AGAIN: Failed to resolve registry.npmjs.org` (DNS). This environment shows the same condition: `getent hosts registry.npmjs.org pypi.org` returns nothing (rc=2). Treat the 99/1 as the owner's result; it was not produced in this session.

## Exact blocker
`pip download fastapi` fails: `Failed to resolve 'pypi.org'`. `npm view react version` fails with a proxy network error. Package installs are also disabled for this
account. GitHub over git worked, which was used only for license research. Enable network access for package installs (account setting), start a new chat, or run the commands below on your machine.

## Executed and passed
| Command | Result |
|---|---|
| `cd backend; python3 -m pytest --noconftest -q tests/test_engine.py tests/test_body_limit.py tests/test_similarity.py tests/test_multiroot.py tests/test_local_agent.py` | **58 passed, 1 skipped** |
| `python3 -m compileall -q app tests migrations smartscan_agent.py` | OK (syntax only) |
| esbuild bundle of `src/utils/format.test.ts` + `src/services/api.test.ts`, run with `node --test` against a local vitest-compatible shim | 8 passed, 0 failed (**not run under vitest**) |
| `tsc --noEmit --strict` on `services/api.ts`, `types/api.ts`, `utils/format.ts` | no errors |
| `tsc --strict --noImplicitAny false` over ALL 41 frontend files against **hand-written stubs** for react, react-router, TanStack Query, recharts, lucide, sonner, radix, cva (not the real type packages) | no errors after fixing 1 real error (`SettingsPage.tsx`: `DEFAULTS.theme` was typed as the literal `"system"`). Checks my code against `types/api.ts` and `common.tsx` only; says nothing about library typings or `noImplicitAny` |
| esbuild parse of every `.ts`/`.tsx` under `frontend/src` | no syntax errors |
| Source searches (dangerous calls, secrets, external URLs) | nothing found; see `SECURITY.md` |

The skipped test needs a non-root user; the permission-error path is also covered by an injected `PermissionError` test (passed). `--noconftest` was used because `conftest.py` imports FastAPI.

## Not run (no result exists)
- `tests/test_api.py` (26) and `tests/test_api_v2.py` (15, new): cannot import FastAPI. These cover multi-folder API, analytics, similarity persistence, deletion across roots and the migration/index comparison.
- Alembic migrations 0001-0003, ORM models, all FastAPI routes, SSE, static serving, folder dialog.
- Frontend: `npm install`, `npm run typecheck`, `npm test` (vitest), `npm run build`, any page rendering, responsive/dark-mode/accessibility checks, TypeScript checking of all React files.
- Windows: Recycle Bin, NTFS junctions, long paths, locked files, drive letters, folder dialog, PyInstaller build, installer.
- Large-corpus similarity performance; real scanned/complex PDFs; `pip-audit`, `npm audit`.

## Known issues / risks
See `PROJECT_AUDIT.md` section 4 and `SECURITY.md`. First real runs on your machine will probably surface type errors in the frontend and possibly API bugs: the new code was written without being able to execute it.

## Rebrand check (rename to ARS Scan Detector, 2026-11-28)
Environment this time: Linux container, **no pytest, no FastAPI/SQLAlchemy, no npm packages, no network**.
| Check | Result |
|---|---|
| `python3 -m compileall -q app tests migrations smartscan_agent.py` | OK (syntax only) |
| `tests/test_branding.py` (3 tests, run directly with plain Python because pytest is missing here) | 3 passed |
| `smartscan_agent.configure_environment` and `local.data_dir` called directly | OK (not the full pytest suite) |
| esbuild syntax check of the 7 changed `.ts`/`.tsx` files | OK |
| `tsc --strict` on `services/api.ts`, `types/api.ts`, `utils/format.ts` | 1 error: `import.meta.env` unknown because the Vite client types are not installed here. The original code gives the same error with the same command, so it is an environment gap, not a rebrand regression. This is **not** a pass of `npm run typecheck`. |
| `BrandLogo` server-rendered with react-dom/server | renders; `aria-hidden` when decorative, `role="img"` when titled |
| Logo rendered to PNG and viewed | legible at 256 px |
**Not run:** the backend pytest suite, the new `test_api_documentation_title_is_ars_scan_detector` (needs FastAPI), `tsc --noEmit` on the whole frontend, `npm run build`, vitest, any page in a browser, responsive check, PyInstaller build, Inno Setup build.

## Backend startup / Application Control work (2026-11-28)
Environment: Linux, Python 3.12, numpy/scikit-learn/pypdf/python-docx present; **no pytest, FastAPI, SQLAlchemy, Alembic, pydantic, uvicorn; no network.** The reported Windows DLL error could **not** be reproduced here.
| Check | Result |
|---|---|
| Static import audit of all 29 backend modules (115 `from app... import` names resolved by AST) | no unresolved names |
| `app.main:app` is the FastAPI entry point; all 7 routers registered | confirmed by reading `main.py` |
| Frontend calls vs backend routes (every call in `api.ts` and the SSE hook) | all map to an existing route and parameter name; no mock data found in `frontend/src` |
| numpy/scikit-learn imported lazily; real `find_similar` and `compare_documents` run | works (1 group found from 3 test documents) |
| Same calls with numpy/sklearn imports forced to fail with the Windows message | raise `SimilarityUnavailable` with a path-free message |
| `tests/test_environment_tool.py` (5 tests) run with a minimal runner | 5 passed (pytest itself was not available) |
| `tests/test_branding.py` (3 tests) | 3 passed |
| Frontend tests (3 files, now 18 tests incl. 2 new) bundled with esbuild and run on `node:test` with a vitest shim | 18 passed (**not real vitest**; you reported 16 passing in vitest before the 2 new tests) |
| `tsc --strict` over the 3 test files with vitest type stubs | no errors |
| `compileall` backend | OK |
**Not run here:** `alembic upgrade head`, the backend pytest suite (including the new `test_api_documentation_title_is_ars_scan_detector`), uvicorn, any HTTP request, `npm run build` and real vitest after these edits. The Duplicates "Internal Server Error" was not reproduced and no defect in `duplicates.py` was found by reading it.
