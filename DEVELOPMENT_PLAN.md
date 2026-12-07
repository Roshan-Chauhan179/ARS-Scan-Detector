# Development plan

Updated 2026-11-28. Decisions D1 to D4 were taken as approved by the owner's instruction to implement analytics, similarity storage, multi-folder scanning and free UI components.

## Decisions
| # | Decision | State |
|---|---|---|
| D1 | Per-scan extension statistics table (migration 0002) | Implemented (untested at API level) |
| D2 | Persist similarity results (migration 0003) | Implemented (untested at API level) |
| D3 | Multi-folder scans; deletion scope = all scanned folders | Implemented (core verified, API untested) |
| D4 | shadcn/ui (MIT) integrated | Implemented (never rendered) |
| D5 | Project LICENSE | **Open: owner must choose** |
| D6 | Terms and Privacy are drafts and need legal review | Open |

## Blockers
1. No network for pip/npm (PyPI DNS failure, npm proxy error; installs disabled for the account). Prevents: installing backend deps, running 41 API tests, `npm install`, `npm run typecheck`, `npm run build`, vitest, lock files, `pip-audit`/`npm audit`.
2. No Windows machine. Prevents: Recycle Bin, NTFS junction, long path, locked file, folder dialog tests; PyInstaller build; installer.

## Phase status
| Phase | Status |
|---|---|
| 1 Audit | Done |
| 2 Missing features | Done |
| 3 Free UI research and license verification | Done (LICENSE files read from GitHub clones) |
| 4 Integrate UI components | Done in source; not compiled |
| 5 Frontend pages and API integration | Written; not compiled or rendered |
| 6 Backend APIs and analytics | Written; not executed |
| 7 Similarity | Engine verified; API/DB/UI written, not executed |
| 8 Windows support | Agent, junction handling, drive listing, folder dialog written; Windows untested |
| 9 Security and privacy | Documents written; code sweep done; no external review |
| 10 Tests | 58 passed, 1 skipped; 41 API tests and all frontend build steps blocked |
| 11 Packaging | Spec, script and installer script written; never run |
| 12 Docs and GitHub readiness | Docs done; nothing committed or pushed; no GitHub remote configured |

## Next steps on a networked machine, in order
1. `pip install -r backend/requirements.txt`, then `pytest -v`; fix failures (expect some, the API code was never run).
2. `npm install`, `npm run typecheck`, fix type errors, `npm test`, `npm run build`; commit `package-lock.json`.
3. Run `python backend/smartscan_agent.py`, scan a test folder, try every page, check dark mode and a narrow window.
4. On Windows 10/11: Recycle Bin, junctions, long paths, locked files, external drives, folder dialog.
5. `packaging\build_windows.ps1`, run the `.exe` on a clean machine, then the installer.
6. Choose a LICENSE, review Terms/Privacy, add screenshots, then ask to commit and push.
