# Security policy

Status: pre-release. No independent security review or penetration test has been done. The notes below come from reading the code and from the tests listed in `TEST_REPORT.md`.

## Design
- Local only: the server binds to 127.0.0.1; Host and Origin allow-lists block DNS rebinding and other websites calling the API (including `POST /api/local/pick-folder`); optional `X-SmartScan-Token`.
- Request bodies are limited by counting received bytes (7 unit tests passed).
- Deletion accepts file ids of a completed scan, never client paths; allowed only inside the scanned folders (every selected folder); suggested keep copy and last copy protected; each file re-hashed first; Recycle Bin only; explicit `confirm: true`.
- Scan roots: absolute, existing, readable; drive roots and system folders refused; symlinks and Windows junctions are skipped (junction handling simulated in a test, not tested on NTFS).
- Static file serving (`app/utils/static.py`) resolves inside the web-app folder only; traversal attempts, backslashes and NUL bytes are rejected (test passed).
- Similarity compare and folder-dialog endpoints use ids or no input, not client-supplied paths. Search text is escaped for LIKE.
- Errors are sanitized; submitted values are not echoed. No secrets are in the repository (pattern search, 2026-11-28). Source search found no `eval`, `exec`, `subprocess`, `pickle`, `shell=True` or raw string-built SQL in `backend/app`.

## Known gaps
- No rate limiting. The API token cannot be used with the bundled UI.
- PDF and DOCX parsers (pypdf, python-docx) process untrusted files; size (25 MB) and page (200) limits exist but a crafted file could still use much CPU or memory. Keep dependencies updated.
- Not run: `pip-audit`, `npm audit`, any fuzzing, Windows-specific tests (Recycle Bin, locked files, long paths, reparse points).
- A database commit failure after files were moved loses the deletion record.
- The built `.exe` is unsigned.

## Reporting
Report vulnerabilities privately to the repository owner. Contact address: TO BE SET BY OWNER.
