r"""ARS Scan Detector one-click launcher (development mode: FastAPI backend + Vite frontend).

Used by START.bat and STOP.bat in the project root. Standard library only, so it runs with the project's own
virtual environment without installing anything.

    python launcher\ars_launcher.py start [--no-browser]
    python launcher\ars_launcher.py stop

What `start` does, in order:
  1. Runs backend\tools\check_environment.py (reports missing or Windows-policy-blocked packages) and stops if a required one fails.
  2. Checks Node.js / npm and that frontend\node_modules exists (runs `npm install` ONLY when it is missing).
  3. Checks ports 8000 and 5173. A port already served by this app is reused, never started twice.
     A port used by anything else is reported and nothing is started.
  4. Runs `alembic upgrade head` ONLY when the SQLite database is missing or behind the code, after copying the
     existing database to backend\db_backups\.
  5. Starts the backend and the frontend hidden in the background (logs in .ars-run\), waits until both answer,
     opens the default browser.
If anything fails, the servers started during this run are stopped again, and the log tail is shown.

`stop` only stops servers that `start` itself launched, and only after confirming the process listening on the port is
the one that was recorded. Existing project files and the database are never deleted or overwritten.
"""
import argparse
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path

APP_NAME = "ARS Scan Detector"
ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
RUN = ROOT / ".ars-run"
STATE_FILE = RUN / "state.json"
HOST = "127.0.0.1"
BACKEND_PORT = 8000   # fixed: frontend\vite.config.ts proxies /api to this port
FRONTEND_PORT = 5173  # fixed: the backend's default CORS allow-list contains only this port
IS_WIN = os.name == "nt"
NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never send localhost checks through a proxy


def say(msg=""):
    print(msg, flush=True)


def fail(title, *lines):
    say()
    say("=" * 70)
    say(f"  ERROR: {title}")
    say("=" * 70)
    for line in lines:
        say(f"  {line}" if line else "")
    say()


# ---------------------------------------------------------------- probes

def http_get(url, timeout=2.0):
    try:
        with NO_PROXY_OPENER.open(url, timeout=timeout) as r:
            return r.status, r.read(300_000).decode("utf-8", "replace")
    except Exception:
        return None, ""


def port_in_use(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.6)
    try:
        return s.connect_ex((HOST, port)) == 0
    finally:
        s.close()


def backend_is_ours():
    status, body = http_get(f"http://{HOST}:{BACKEND_PORT}/api/health")
    try:
        return status == 200 and json.loads(body).get("status") == "ok"
    except ValueError:
        return False


def frontend_is_ours():
    status, body = http_get(f"http://{HOST}:{FRONTEND_PORT}/")
    return status == 200 and APP_NAME in body


def find_listener_pid(port):
    """PID of the process listening on 127.0.0.1:<port>, or None when it cannot be determined."""
    try:
        if IS_WIN:
            out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, errors="replace", timeout=20).stdout
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 5 and parts[0].upper() == "TCP" and parts[3].upper() == "LISTENING" and parts[1].rsplit(":", 1)[-1] == str(port):
                    return int(parts[4])
        else:  # best effort, used for development of this script on Linux/macOS
            out = subprocess.run(["ss", "-ltnpH"], capture_output=True, text=True, errors="replace", timeout=20).stdout
            for line in out.splitlines():
                if re.search(rf":{port}\s", line):
                    m = re.search(r"pid=(\d+)", line)
                    if m:
                        return int(m.group(1))
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def process_name(pid):
    if not pid:
        return "unknown"
    try:
        if IS_WIN:
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace", timeout=20).stdout
            m = re.match(r'"([^"]+)"', out.strip())
            return m.group(1) if m else "unknown"
        return Path(f"/proc/{pid}/comm").read_text().strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def pid_alive(pid):
    if not pid:
        return False
    try:
        if IS_WIN:
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace", timeout=20).stdout
            return f'"{pid}"' in out
        os.kill(pid, 0)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def kill_tree(pid):
    """Stop a process and all of its children (npm -> node, venv python stub -> real python)."""
    if not pid:
        return
    try:
        if IS_WIN:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=30)
        else:
            import signal
            try:
                os.killpg(os.getpgid(pid), signal.SIGTERM)
            except OSError:
                os.kill(pid, signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):
        pass


def wait_port_free(port, seconds=12.0):
    end = time.time() + seconds
    while time.time() < end:
        if not port_in_use(port):
            return True
        time.sleep(0.4)
    return not port_in_use(port)


# ---------------------------------------------------------------- state

def load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(state):
    RUN.mkdir(exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def tail(path, n=25):
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
        return lines[-n:] or ["(log is empty)"]
    except OSError:
        return ["(no log file was written)"]


# ---------------------------------------------------------------- start: preflight

def check_python_environment():
    say("[1/6] Checking the Python environment ...")
    script = BACKEND / "tools" / "check_environment.py"
    if not script.is_file():
        say("      (backend\\tools\\check_environment.py not found; skipping this check)")
        return True
    r = subprocess.run([sys.executable, str(script)], cwd=str(BACKEND), capture_output=True, text=True, errors="replace", timeout=180)
    if r.returncode == 0:
        say("      OK: required Python packages load.")
        return True
    fail("A required Python package is missing or blocked.",
         *(r.stdout + r.stderr).strip().splitlines()[-30:], "",
         "If a package is MISSING, install the project requirements once:",
         f"    \"{sys.executable}\" -m pip install -r \"{BACKEND / 'requirements.txt'}\"",
         "If a package is BLOCKED ('Application Control policy has blocked this file'), see INSTALLATION.md,",
         "section 'DLL load failed ... An Application Control policy has blocked this file'.")
    return False


def check_node():
    say("[2/6] Checking Node.js and npm ...")
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        fail("Node.js / npm was not found on this computer.",
             "Install Node.js 20 or newer (https://nodejs.org), then double-click START.bat again.")
        return None
    try:
        ver = subprocess.run([node, "-v"], capture_output=True, text=True, errors="replace", timeout=20).stdout.strip()
        major = int(re.match(r"v(\d+)", ver).group(1))
    except (AttributeError, ValueError, OSError, subprocess.SubprocessError):
        ver, major = "unknown", 99
    if major < 18:
        fail(f"Node.js {ver} is too old.", "Install Node.js 20 or newer (https://nodejs.org), then double-click START.bat again.")
        return None
    say(f"      OK: Node.js {ver}")
    return npm


def ensure_frontend_dependencies(npm):
    say("[3/6] Checking frontend packages ...")
    if (FRONTEND / "node_modules" / "vite").is_dir():
        say("      OK: frontend\\node_modules is present (nothing is reinstalled).")
        return True
    say("      frontend\\node_modules is missing. Running 'npm install' once (needs internet) ...")
    r = subprocess.run([npm, "install"], cwd=str(FRONTEND))
    if r.returncode != 0:
        fail("'npm install' failed.", "Check your internet connection, then run START.bat again.",
             f"To see the full error, run in a terminal:  cd \"{FRONTEND}\"  then  npm install")
        return False
    say("      OK: frontend packages installed.")
    return True


def classify_ports():
    """Returns (backend_state, frontend_state), each 'free' | 'ours', or None after printing a conflict error."""
    say("[4/6] Checking ports 8000 and 5173 ...")
    result = []
    for name, port, ours in (("backend", BACKEND_PORT, backend_is_ours), ("frontend", FRONTEND_PORT, frontend_is_ours)):
        if not port_in_use(port):
            say(f"      Port {port} is free ({name} will be started).")
            result.append("free")
        elif ours():
            say(f"      Port {port} is already serving {APP_NAME} ({name} is NOT started a second time).")
            result.append("ours")
        else:
            pid = find_listener_pid(port)
            fail(f"Port {port} is already in use by another program, so the {name} cannot start.",
                 f"Process: {process_name(pid)}" + (f" (PID {pid})" if pid else ""),
                 "Close that program, or find it with:  netstat -ano | findstr :" + str(port),
                 "Nothing was started. Your files and database were not touched.")
            return None
    return tuple(result)


# ---------------------------------------------------------------- start: migrations

def migration_state():
    """('needed' | 'current', reason, sqlite_file_or_None)"""
    url = os.getenv("SMARTSCAN_DB_URL", "sqlite:///./smartscan.db")
    m = re.match(r"sqlite:///(.+?)(\?.*)?$", url)
    if not m or m.group(1) == ":memory:":
        return "needed", "non-SQLite database: 'alembic upgrade head' is safe to repeat and changes nothing when already current", None
    p = Path(m.group(1))
    p = p if p.is_absolute() else (BACKEND / p)
    if not p.exists() or p.stat().st_size == 0:
        return "needed", f"database file does not exist yet ({p})", None
    try:
        sys.path.insert(0, str(BACKEND / "tools"))
        import check_environment as ce
        head = ce.migration_head()
    except Exception as e:  # noqa: BLE001
        return "needed", f"could not read the latest migration ({e}); running 'alembic upgrade head' (safe to repeat)", p
    con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    try:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        cur = con.execute("SELECT version_num FROM alembic_version").fetchone() if "alembic_version" in tables else None
    finally:
        con.close()
    if cur is None:
        return "needed", "database has no migration version recorded", p
    if head and cur[0] != head:
        return "needed", f"database is at {cur[0]}, code is at {head}", p
    return "current", f"database is up to date ({cur[0]})", p


def run_migrations():
    say("[5/6] Checking the database ...")
    try:
        state, reason, db_file = migration_state()
    except (sqlite3.Error, OSError) as e:
        fail("The database could not be inspected.", str(e), "Nothing was changed.")
        return False
    if state == "current":
        say(f"      OK: {reason}. No migration needed.")
        return True
    say(f"      Migration needed: {reason}.")
    if db_file is not None and db_file.exists() and db_file.stat().st_size > 0:
        backups = BACKEND / "db_backups"
        backups.mkdir(exist_ok=True)
        dest = backups / f"{db_file.stem}-before-migration-{datetime.now():%Y%m%d-%H%M%S}{db_file.suffix}"
        shutil.copy2(db_file, dest)
        say(f"      Backup of your database saved: {dest}")
    r = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=str(BACKEND), capture_output=True, text=True, errors="replace", timeout=600)
    if r.returncode != 0:
        out = (r.stdout + r.stderr).strip()
        hint = []
        if "application control" in out.lower() or "dll load failed" in out.lower():
            hint = ["", "Windows blocked a compiled package. See INSTALLATION.md, section 'DLL load failed ... An Application Control policy has blocked this file'."]
        fail("The database migration failed, so the servers were NOT started.", *out.splitlines()[-20:], *hint, "",
             "Your original database was backed up before the migration (see the backup path above, if one was made).")
        return False
    say("      OK: database migrated to the latest version.")
    return True


# ---------------------------------------------------------------- start: servers

def spawn(cmd, cwd, log_name, extra_env=None):
    RUN.mkdir(exist_ok=True)
    log = RUN / log_name
    env = os.environ.copy()
    env.update(extra_env or {})
    kw = dict(cwd=str(cwd), stdin=subprocess.DEVNULL, stderr=subprocess.STDOUT, env=env)
    if IS_WIN:
        kw["creationflags"] = 0x08000000 | 0x00000200  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP: no console window, survives closing START's window
    else:
        kw["start_new_session"] = True
    with open(log, "wb") as fh:
        fh.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} started: {' '.join(cmd)}\n".encode("utf-8", "replace"))
        fh.flush()
        proc = subprocess.Popen(cmd, stdout=fh, **kw)
    return proc, log


def wait_until(check, proc, seconds):
    """'ok' | 'exited' | 'timeout'"""
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return "ok"
        if proc.poll() is not None:
            return "ok" if check() else "exited"
        time.sleep(0.5)
    return "ok" if check() else "timeout"


def start_server(name, cmd, cwd, log_name, check, port, seconds, extra_env=None):
    proc, log = spawn(cmd, cwd, log_name, extra_env)
    say(f"      Starting {name} (PID {proc.pid}), waiting for it to answer on port {port} ...")
    outcome = wait_until(check, proc, seconds)
    if outcome == "ok":
        say(f"      OK: {name} is running at http://{HOST}:{port}")
        return {"started": True, "root_pid": proc.pid, "listener_pid": find_listener_pid(port), "log": str(log)}
    why = "exited right after starting" if outcome == "exited" else f"did not answer within {int(seconds)} seconds"
    kill_tree(proc.pid)
    fail(f"The {name} {why}.", f"Last lines of {log}:", "", *["    " + x for x in tail(log)], "",
         "Common causes: a Python/Node package error, a port conflict, or a Windows Application Control block (see INSTALLATION.md).")
    return None


def cmd_start(open_browser=True):
    say(f"\n  {APP_NAME} - starting ...\n")
    os.chdir(BACKEND)  # relative database path (./smartscan.db) must resolve exactly as it does for alembic and uvicorn
    if os.getenv("SMARTSCAN_API_TOKEN"):
        say("  NOTE: SMARTSCAN_API_TOKEN is set in this environment. The web UI cannot send that token, so the pages will show 401 errors.\n")
    if not check_python_environment():
        return 1
    npm = check_node()
    if not npm or not ensure_frontend_dependencies(npm):
        return 1
    ports = classify_ports()
    if ports is None:
        return 1
    be_state, fe_state = ports
    if be_state == "free" and not run_migrations():
        return 1
    if be_state == "ours":
        say("[5/6] Backend already running; database check skipped.")

    old = load_state()
    entries, started_now = {}, []
    say("[6/6] Starting servers ...")
    if be_state == "free":
        e = start_server("backend", [sys.executable, "-m", "uvicorn", "app.main:app", "--host", HOST, "--port", str(BACKEND_PORT)],
                         BACKEND, "backend.log", backend_is_ours, BACKEND_PORT, 60)
        if e is None:
            return 1
        entries["backend"] = e
        started_now.append(e)
    else:
        lp = find_listener_pid(BACKEND_PORT)
        prev = old.get("backend")
        entries["backend"] = prev if prev and prev.get("started") and prev.get("listener_pid") == lp else {"started": False, "listener_pid": lp}
    if fe_state == "free":
        # CI=true: Vite otherwise exits when its (hidden) stdin closes. --strictPort: never fall back to another port (CORS allows 5173 only).
        e = start_server("frontend", [npm, "run", "dev", "--", "--strictPort"], FRONTEND, "frontend.log", frontend_is_ours, FRONTEND_PORT, 90, {"CI": "true"})
        if e is None:
            for s in started_now:  # leave nothing half-started
                kill_tree(s["root_pid"])
                kill_tree(s["listener_pid"])
            return 1
        entries["frontend"] = e
    else:
        lp = find_listener_pid(FRONTEND_PORT)
        prev = old.get("frontend")
        entries["frontend"] = prev if prev and prev.get("started") and prev.get("listener_pid") == lp else {"started": False, "listener_pid": lp}
    save_state(entries)

    status, _ = http_get(f"http://{HOST}:{FRONTEND_PORT}/api/health")
    if status != 200:
        say("      WARNING: the frontend could not reach the backend through its /api proxy. The page may show errors.")

    url = f"http://{HOST}:{FRONTEND_PORT}"
    say(f"\n  {APP_NAME} is running:  {url}")
    say(f"  Logs: {RUN}")
    say("  The servers keep running in the background after this window closes. Double-click STOP.bat to stop them.\n")
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            say(f"  Could not open the browser automatically. Open {url} yourself.")
    return 0


# ---------------------------------------------------------------- stop

def stop_one(name, port, entry, identity):
    if not entry or not entry.get("started"):
        if port_in_use(port):
            say(f"  {name}: running on port {port} but NOT started by START.bat - left alone.")
        else:
            say(f"  {name}: not running.")
        return True
    if not port_in_use(port):
        say(f"  {name}: already stopped.")
        return True
    listener = find_listener_pid(port)
    recorded = entry.get("listener_pid")
    if recorded and listener != recorded:
        say(f"  {name}: port {port} is now used by a different process (PID {listener}, {process_name(listener)}) - NOT stopped.")
        return False
    if not recorded and not (identity() and pid_alive(entry.get("root_pid"))):
        say(f"  {name}: could not confirm that the process on port {port} is the one START.bat launched - NOT stopped.")
        return False
    say(f"  {name}: stopping (PID {listener or entry.get('root_pid')}) ...")
    kill_tree(listener)
    if pid_alive(entry.get("root_pid")):
        kill_tree(entry.get("root_pid"))
    if wait_port_free(port):
        say(f"  {name}: stopped.")
        return True
    say(f"  {name}: port {port} is still busy after stopping. Close it manually (Task Manager).")
    return False


def cmd_stop():
    say(f"\n  {APP_NAME} - stopping ...\n")
    state = load_state()
    if not state:
        say("  No servers started by START.bat are recorded. Nothing to stop.")
        for name, port in (("backend", BACKEND_PORT), ("frontend", FRONTEND_PORT)):
            if port_in_use(port):
                say(f"  (Port {port} is in use by something else; it was not started by START.bat, so it is left alone.)")
        return 0
    ok_fe = stop_one("frontend", FRONTEND_PORT, state.get("frontend"), frontend_is_ours)
    ok_be = stop_one("backend", BACKEND_PORT, state.get("backend"), backend_is_ours)
    if ok_fe and ok_be:
        try:
            STATE_FILE.unlink()
        except OSError:
            pass
        say("\n  All servers started by START.bat are stopped.\n")
        return 0
    say("\n  Some servers could not be stopped safely (see above).\n")
    return 1


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # a Windows console code page must never crash the launcher while it prints an error
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=f"{APP_NAME} one-click launcher")
    ap.add_argument("command", choices=["start", "stop"])
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser")
    a = ap.parse_args(argv)
    try:
        return cmd_start(not a.no_browser) if a.command == "start" else cmd_stop()
    except KeyboardInterrupt:
        say("\n  Cancelled.")
        return 1
    except Exception as e:  # noqa: BLE001
        fail("Unexpected launcher error.", f"{type(e).__name__}: {e}", "Nothing was deleted or overwritten.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
