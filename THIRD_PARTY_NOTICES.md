# Third-party notices

ARS Scan Detector's own license has not been chosen by the owner yet (see `DEVELOPMENT_PLAN.md`).

## shadcn/ui (copied source)

The files in `frontend/src/components/ui/` (button, card, badge, dialog, alert-dialog, table, tabs, progress, input, label,
checkbox, switch, slider, select, skeleton, separator, sheet, tooltip, alert, textarea, sonner) were copied from
https://github.com/shadcn-ui/ui (`apps/v4/registry/new-york-v4/ui/`, commit `0e5b2e621a9ee4cf6a604bbe6c5c0d5b70561eb4`)
and adapted: monorepo import aliases replaced with relative paths, `"use client"` removed, and `sonner.tsx` uses this
app's theme hook instead of `next-themes`. License text, copied verbatim from the repository's `LICENSE.md`:

---

MIT License

Copyright (c) 2023 shadcn

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

---

## Runtime and build dependencies (installed by package managers, not copied)

Licenses below were read from each project's LICENSE file on GitHub on 2026-11-28. Exact installed versions could not be
checked because npm and PyPI were unreachable; re-run `npm ls` / `pip-licenses` after installing.

See `OPEN_SOURCE_FRONTEND_RESEARCH.md` for the table.
