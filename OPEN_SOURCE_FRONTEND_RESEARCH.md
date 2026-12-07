# Open-source frontend research and license verification

Verified 2026-11-28 by cloning each repository from GitHub (`git clone --depth 1`) and reading its LICENSE file, the
latest commit date and its `package.json`. npm and PyPI could not be reached, so nothing here was checked against the
published packages. Replaces the earlier unverified `OPEN_SOURCE_RESEARCH.md`.

## UI templates and component libraries evaluated

| Repository | License (read from file) | Last commit | Stack | Decision |
|---|---|---|---|---|
| [shadcn-ui/ui](https://github.com/shadcn-ui/ui) | MIT (`LICENSE.md`, "Copyright (c) 2023 shadcn") | 2026-11-25 | React, Tailwind 4, Radix, Vite-compatible | **Integrated.** 21 component files copied into `frontend/src/components/ui/` and used through `components/common.tsx` |
| [satnaing/shadcn-admin](https://github.com/satnaing/shadcn-admin) | MIT (Sat Naing) | 2026-11-27 | React 19, Vite, Tailwind 4, TanStack Router | Reviewed for layout ideas only. **No code copied**, so no notice owed. Uses a different router |
| [TailAdmin free-react-tailwind-admin-dashboard](https://github.com/TailAdmin/free-react-tailwind-admin-dashboard) | MIT (TailAdmin) | 2026-11-17 | React 19, Vite, Tailwind 4 | Not used. Whole-template approach would replace the existing architecture. The vendor also sells a paid Pro version |
| [themesberg/flowbite-react](https://github.com/themesberg/flowbite-react) | MIT (Bergside Inc.) | 2026-10-30 | React, Tailwind | Not used (would duplicate shadcn components) |
| [tremorlabs/tremor](https://github.com/tremorlabs/tremor) | Apache-2.0 | 2025-10-10 | React 18, Tailwind 4 | Not used. Recharts is already in the project; Tremor activity is older |
| Tabler | not evaluated | | | Not cloned |

All five evaluated licenses permit personal and commercial use with attribution. Only code that was actually copied
(shadcn/ui) needs the notice, which is in `THIRD_PARTY_NOTICES.md`.

**Why shadcn/ui:** MIT, most recently maintained, copy-in model (no runtime lock-in), already Tailwind 4 and TypeScript,
accessible primitives from Radix (focus trap, keyboard handling), and it fits the existing token system. The project's
design tokens in `src/styles/tokens.css` were mapped onto shadcn's semantic names, so the components follow the app's
light and dark themes. The Dashboard layout and sidebar already in the project were kept.

## Dependencies (license read from LICENSE file)

| Package (repository) | License | Last commit |
|---|---|---|
| react (facebook/react) | MIT | 2026-11-25 |
| react-router (remix-run/react-router) | MIT | 2026-11-27 |
| @tanstack/react-query (TanStack/query) | MIT | 2026-11-28 |
| recharts | MIT | 2026-11-28 |
| lucide-react (lucide-icons/lucide) | ISC | 2026-11-27 |
| radix-ui (radix-ui/primitives) | MIT | 2026-10-14 |
| class-variance-authority (joe-bell/cva) | Apache-2.0 | 2026-11-23 |
| clsx (lukeed/clsx) | MIT | 2024-04-22 |
| tailwind-merge (dcastil/tailwind-merge) | MIT | 2026-11-20 |
| sonner (emilkowalski/sonner) | MIT | 2026-08-10 |
| tw-animate-css (Wombosvideo/tw-animate-css) | MIT | 2026-02-28 |
| tailwindcss (tailwindlabs/tailwindcss) | MIT | 2026-11-25 |
| vite (vitejs/vite), vitest (vitest-dev/vitest) | MIT | 2026-11-27 |
| typescript (microsoft/TypeScript) | Apache-2.0 | 2026-11-26 |
| fastapi | MIT | 2026-11-18 |
| pydantic | MIT | 2026-11-25 |
| sqlalchemy, alembic | MIT | 2026-11-24 / 2026-11-22 |
| uvicorn, httpx | BSD-3-Clause (text read) | 2026-11-24 / 2026-11-26 |
| scikit-learn | BSD-3-Clause | 2026-11-27 |
| pypdf | BSD-3-Clause (text read) | 2026-11-27 |
| python-docx | MIT | 2025-06-16 (not recently active; works with current Python in tests) |
| send2trash | BSD-3-Clause (text read) | 2026-11-12 |
| pytest | MIT | 2026-11-27 |
| pyinstaller (build tool only) | GPL-2.0-or-later **with Bootloader exception** | 2026-11-22 |

PyInstaller: its license text grants permission to embed its bootloader in combined programs and distribute them without
GPL restrictions from those files. This is the project's own wording, not legal advice; the owner should confirm before
distributing a built `.exe`.

## Not verified
- Versions that npm/pip will actually resolve; transitive dependency licenses; `npm audit` and `pip-audit` results.
- Visual result: the UI was never rendered (no packages, no browser build).
