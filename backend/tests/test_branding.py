"""Guards the rename to ARS Scan Detector: the old product name must not appear in user-facing files.

Internal identifiers that are kept on purpose for compatibility (SMARTSCAN_* variables, X-SmartScan-Token, smartscan.db,
smartscan_agent.py, logger names, the %LOCALAPPDATA%\\SmartScanAI data folder) are allowed.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCAN = ["frontend/index.html", "frontend/package.json", "frontend/public", "frontend/src", "backend/app", "packaging", "docs",
        "INSTALLATION.md", "USER_GUIDE.md", "PRIVACY.md", "TERMS.md", "SECURITY.md", "API_DOCUMENTATION.md", "FRONTEND_README.md", ".env.example"]
OLD_NAME = re.compile(r"(?i:smartscan ai|smart scan)|SmartScan(?![-_.A-Za-z])")  # lowercase internal names (loggers, DB file) are allowed
OLD_EXE = re.compile(r"(?<!LOCALAPPDATA%\\)(?<!LOCALAPPDATA%\\\\)SmartScanAI")  # data-folder name is allowed


def _files():
    for entry in SCAN:
        p = ROOT / entry
        if p.is_file():
            yield p
        elif p.is_dir():
            for f in p.rglob("*"):
                if f.is_file() and f.suffix.lower() in {".py", ".ts", ".tsx", ".md", ".html", ".json", ".svg", ".css", ".iss", ".spec", ".ps1", ".txt", ".example", ""}:
                    yield f


def test_no_old_product_name_in_user_facing_files():
    bad = []
    for f in _files():
        for n, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if OLD_NAME.search(line):
                bad.append(f"{f.relative_to(ROOT)}:{n}: {line.strip()[:100]}")
    assert not bad, "old name found:\n" + "\n".join(bad)


def test_old_executable_name_only_in_data_folder_references():
    bad = []
    for f in _files():
        if f.name == "local.py":  # holds the data-folder path on purpose
            continue
        for n, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if OLD_EXE.search(line):
                bad.append(f"{f.relative_to(ROOT)}:{n}: {line.strip()[:100]}")
    assert not bad, "old executable/folder name found:\n" + "\n".join(bad)


def test_new_name_is_present_where_users_see_it():
    assert "<title>ARS Scan Detector" in (ROOT / "frontend/index.html").read_text(encoding="utf-8")
    assert 'title="ARS Scan Detector API"' in (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
    assert "ARS Scan Detector" in (ROOT / "frontend/src/layouts/AppLayout.tsx").read_text(encoding="utf-8")
    assert "AppName=ARS Scan Detector" in (ROOT / "packaging/smartscan.iss").read_text(encoding="utf-8")
    assert 'name="ARSScanDetector"' in (ROOT / "packaging/smartscan.spec").read_text(encoding="utf-8")
