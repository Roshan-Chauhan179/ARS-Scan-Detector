# ARS Scan Detector frontend

Status: source written; **never installed, type-checked, built, rendered or run** (npm was unreachable when it was written).
What was run: `tsc --strict` on the React-free files (`services/api.ts`, `types/api.ts`, `utils/format.ts`): clean. The API-client and format unit
tests (8 tests) passed under a small vitest-compatible shim, not under vitest. All files parse with esbuild. A type check of all files against hand-written library stubs also passed (see `TEST_REPORT.md`); it is not a substitute for `npm run typecheck`.

## Run
```powershell
cd frontend
npm install        # then commit package-lock.json
npm run dev        # http://127.0.0.1:5173, /api proxied to http://127.0.0.1:8000
npm run typecheck
npm test
npm run build      # outputs frontend/dist, served by the local agent
```
Node 20+. Expect to fix type errors on the first `npm run typecheck`: React 19 and the copied shadcn components have not been compiled together here.

## Structure
`src/components/ui/` copied shadcn/ui (MIT, see `THIRD_PARTY_NOTICES.md`) · `src/components/common.tsx` app wrappers (Button, Card, Modal, tables, states) ·
`src/layouts/AppLayout.tsx` sidebar, top bar, theme · `src/pages/` one file per page · `src/services/api.ts` the single typed API client · `src/styles/tokens.css` design tokens.

## Pages and the endpoints behind them
| Page | Endpoints |
|---|---|
| Dashboard | `/api/dashboard/stats` |
| Scan Files | `POST /api/scans` (multi-folder), SSE `/api/scans/{id}/progress`, cancel, errors, `/api/local/info`, `/api/local/pick-folder` |
| Duplicates | `/api/duplicates`, `/api/deletion/preview`, `/api/deletion/confirm` |
| Similar Documents | `/api/similarity/*` |
| Analytics | `/api/analytics/overview`, `/file-types`, `/history` |
| History | `/api/scans`, scan errors |
| Settings | `/api/settings`, `DELETE /api/history` |
| Help, About, Privacy, Terms | static text (Privacy and Terms are drafts for owner review) |

## Known limitations
Responsive layout changes (phones, tablets, desktops) are documented in `RESPONSIVE_COMPATIBILITY.md`; they are **unverified in a browser**. The scanner only runs on the Windows computer hosting it and is not available from phones or tablets.
No pause, no file preview, no ESLint, no component or browser tests, responsive and dark-mode appearance never viewed, `SMARTSCAN_API_TOKEN` incompatible with the bundled UI.
