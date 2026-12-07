# Privacy

ARS Scan Detector is designed to work entirely on your computer. This is a description of what the code does, written from the
source; it is not a legal policy and has had no legal review.

**What is processed.** Folder paths you choose, file names, sizes, modification times and SHA-256 hashes (to find duplicates), and, only when you run a
similarity analysis, the text of supported documents (TXT, MD, CSV, LOG, PDF, DOCX), which is read in memory.

**What is stored (local SQLite database).** Scan records (folders, counts, sizes, timing), per-extension totals, errors with file paths, for duplicate
groups the name, path, size, hash and date of each member, deletion records (path, hash, size, outcome), similarity results (file paths, names, sizes, scores,
skipped files with reasons) and your settings. **File contents are not stored.** The database is `smartscan.db` (in `%LOCALAPPDATA%\SmartScanAI` when using the
local agent). Logs (`logs\smartscan.log`) can contain folder paths and error text. Delete these files, or use *Settings > Clear scan history*, to remove the data.
Clearing history does not delete files you scanned. Text excerpts shown in *Compare* are generated on request and not saved.

**What leaves your computer.** Nothing, by design: no uploads, analytics, telemetry or external AI services. The backend listens on 127.0.0.1 only and the
code makes no outgoing network requests (checked by source search on 2026-11-28; not verified with a network monitor). The web UI loads no external fonts or scripts.
Installing dependencies with pip/npm and downloading the project contact their package registries, which is separate from running the app.

**Your responsibilities.** The database holds paths and names that can reveal personal information. Protect your Windows account and backups accordingly. If you
change `SMARTSCAN_ALLOWED_HOSTS` or expose the port beyond localhost, these guarantees no longer hold.
