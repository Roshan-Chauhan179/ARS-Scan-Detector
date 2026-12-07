# Responsive layout and device compatibility

## Two different questions

| | Website / interface compatibility | Local scanner compatibility |
|---|---|---|
| What it is | How the screens look and behave in a browser window | Whether files can actually be scanned, hashed and moved to the Recycle Bin |
| Where it runs | The browser on whatever device shows the page | The Python backend on the Windows computer where ARS Scan Detector is installed |
| Network | n/a | Listens on `127.0.0.1` only (by design; see SECURITY.md). Only that same computer can reach it |
| Windows laptop / desktop | Layout designed for | **Supported** (the target platform) |
| MacBook / Mac desktop | Layout designed for | **Not verified.** Packaging and Recycle Bin wording target Windows |
| Android phone / tablet | Layout designed for, **not tested on real devices** | **Not supported.** Cannot scan the device's storage; cannot reach the PC's scanner |
| iPhone / iPad | Layout designed for, **not tested on real devices** | **Not supported.** Same reason |

A phone or tablet browser's `127.0.0.1` is the phone or tablet itself, so the page cannot talk to the scanner on your PC. Making that work would mean
binding the backend beyond loopback, adding authentication and TLS, and re-reviewing the security model. That was deliberately **not** done here.
Folder paths typed into the app are always read on the scanner's computer, never on the device showing the page.

Upload of individual files from a phone/tablet and the "Choose folder" button on touch devices (`webkitdirectory`) are **untested**; on most
phone browsers the folder button falls back to a plain file picker. The UI says so on those devices.

## What changed in the interface

- **Navigation:** slide-out drawer below 1024 px (phones, tablets, small windows) with a close button, Escape to close, scroll lock, overlay, safe-area insets and 44 px rows; fixed sidebar (collapsible) from 1024 px. Header is sticky and condenses on small screens.
- **No horizontal page scroll:** `overflow-x: clip` on `body`, `min-w-0` on flex/grid children, long paths and hashes wrap. Wide content scrolls inside its own container.
- **Tables to cards:** Duplicates, Cleanup (large/junk/empty), History, Dashboard "Recent scans" and the duplicate Compare dialog render as stacked cards below 768 px and as tables from 768 px.
- **Forms/buttons:** inputs 16 px on touch screens (prevents iOS zoom), 44 px minimum touch targets on `pointer: coarse`, full-width action buttons on phones.
- **Upload / folder UI:** stacked controls on phones, touch wording, bounded file list height, a note about folder picking on touch devices.
- **Charts and stats:** stat cards in 2 columns on phones; chart heights and y-axis gutters shrink on phones; x-axis ticks thin out instead of overlapping; chart grids switch to two columns at 1280 px.
- **Dialogs:** sized to the viewport (`dvh`), stacked buttons on phones.
- **New:** `CompatNotice` (shown only on detected phones/tablets), a "Device compatibility" section in Help, `useMediaQuery`, `utils/device.ts`.

Behaviour, API calls, routes and data handling are unchanged.

## Verification status (honest)

Done in the authoring environment (no internet, so `npm install` could not run):
- Every changed `.ts`/`.tsx` file parses (TypeScript syntax check).
- `utils/device.ts` logic: 10 assertions passed under Node. `device.test.ts` is added for `npm test`.

**Not done:** `npm run typecheck`, `npm run build`, `npm test`, and any rendering in a browser or on real devices. Responsive CSS here is
based on Tailwind breakpoints and has **not been seen rendered**. Run the checklist below before relying on it.

## Manual test checklist

Run `npm install && npm run typecheck && npm test && npm run build`, start the agent, then in Chrome/Edge DevTools device mode (and on real devices if you have them) test widths
**320, 360, 390, 412 (phones), 768, 820, 1024 (tablets), 1280, 1440, 1920 (laptops/desktops)** in portrait and landscape, on every page:

1. No horizontal scrollbar on the page (`document.documentElement.scrollWidth <= innerWidth`).
2. Drawer opens/closes (button, overlay, Escape, route change); resizing past 1024 px closes it.
3. Scan Files: add a path, upload files, cancel; Duplicates: select copies, compare, review deletion, confirm (use test files).
4. Cleanup pages and History: card list below 768 px, table above; selection and pagination work.
5. Dashboard/Analytics: axis labels not clipped, tooltips readable, no overlap at 320 px.
6. Light and dark themes; text zoom 200 %.
7. On a real iPhone/Android: tap targets, no zoom on input focus, safe-area insets.
