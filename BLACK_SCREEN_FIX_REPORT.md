# Black screen fix report

## Root cause (reproduced)
The Dashboard (the index route) reads fields such as `storage_by_type.length`, `scan_activity`, `recent_activity.deletions`
and `latest_scan.root_folders.join()` with no guard. When the API response lacks them (older backend, partially updated
database, or any schema drift) React throws during render. The app had no error boundary, so React unmounted the whole tree
and left `#root` empty. Only the body background remains: `rgb(11, 20, 36)` in dark mode (looks black), white in light mode.
Reproduced in Chromium with a dashboard payload shaped like the earlier backend: `PAGEERROR: Cannot read properties of
undefined (reading 'length')`, root children = 0.
Not the cause (checked): theme colors, Tailwind token mapping, index.html, routing, asset paths, text/background contrast.

NOT CONFIRMED against your machine: I could not see your browser console. If your console shows a different error, send it.
Check it with F12 > Console on the black page.

## Changes
- `src/components/ErrorBoundary.tsx` (new): app-level boundary in `main.tsx`, page-level boundary in `AppLayout.tsx` (resets on navigation, sidebar stays usable).
- `src/services/normalize.ts` (new) and `api.ts`: dashboard, scan list and created scan are normalized (missing arrays become [], numbers 0, `root_folders` rebuilt from `root_folder`).
- `api.ts`: 20 s request timeout so loading cannot hang forever; message distinguishes timeout from unreachable.
- `index.html`: visible "could not start" message if the bundle fails to load or has a module error; themed background before CSS loads.
- `styles/tokens.css`: `html` background token and body `min-height`.
- Tests added: `normalize.test.ts` (6), two new cases in `api.test.ts`.

## Verification actually performed
Real: Chromium 157 (Playwright), React 19.2, real Tailwind 4.3 compiler, esbuild bundle of the app's own source and CSS.
STAND-INS: react-router-dom, @tanstack/react-query, radix-ui, recharts, lucide-react, sonner were replaced by minimal local stand-ins
(not installable offline), and the API was mocked. Charts and icons therefore did not render in these checks.

| Check | Result |
|---|---|
| All 12 routes, dark, mock data | render, 0 low-contrast text elements, no JS errors |
| Index: light, dark, empty, backend-down, mobile 390 px | render |
| Older-shaped dashboard payload (the reproduced crash) | before: blank. after: renders |
| Page crash (null list in settings) | boundary shown, sidebar visible, clicking Dashboard recovers |
| App-level boundary, with and without stylesheet | readable |
| Boot failure: script blocked, bad module export | readable message |
| Frontend unit tests (16) under a Vitest stand-in | 16 passed (6 original api + format + 8 new) |

NOT run: `npm install`, `npm run dev` (Vite), `tsc`, `npm run build`, real Vitest, real router/query/radix/recharts/lucide behavior.
Run `npm install && npm run typecheck && npm test && npm run build` and `npm run dev` on your machine.
