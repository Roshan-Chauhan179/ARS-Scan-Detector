import os, socket, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import pytest
import smartscan_agent as agent
from app.utils import local
from app.utils.static import resolve_static


def test_data_dir_override_and_creation(tmp_path, monkeypatch):
    monkeypatch.setenv("SMARTSCAN_DATA_DIR", str(tmp_path / "data"))
    d = local.data_dir()
    assert d == tmp_path / "data" and d.is_dir()


def test_list_drives_on_this_platform():
    drives = local.list_drives()
    assert drives and all(isinstance(d, str) for d in drives)
    if os.name != "nt":
        assert drives == ["/"]


def test_find_free_port_prefers_requested_and_falls_back():
    free = local.find_free_port(0)
    assert local.find_free_port(free) == free
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); busy = s.getsockname()[1]; s.listen(1)
        other = local.find_free_port(busy)
        assert other != busy and other > 0


def test_picker_disabled_unless_enabled(monkeypatch):
    monkeypatch.delenv("SMARTSCAN_ENABLE_PICKER", raising=False)
    assert local.picker_available() is False


def test_configure_environment_sets_local_only_values(tmp_path):
    (tmp_path / "web").mkdir(); (tmp_path / "web" / "index.html").write_text("<html></html>")
    env = {}
    out = agent.configure_environment(9000, tmp_path, tmp_path / "web", environ=env)
    assert env["SMARTSCAN_DB_URL"].startswith("sqlite:///") and env["SMARTSCAN_DB_URL"].endswith("smartscan.db")
    assert env["SMARTSCAN_ALLOWED_ORIGINS"] == "http://127.0.0.1:9000,http://localhost:9000"
    assert env["SMARTSCAN_ALLOWED_HOSTS"] == "localhost,127.0.0.1"
    assert env["SMARTSCAN_STATIC_DIR"] == str(tmp_path / "web") and env["SMARTSCAN_ENABLE_PICKER"] == "1"


def test_configure_environment_without_build_does_not_set_static_dir(tmp_path):
    env = {}
    agent.configure_environment(9000, tmp_path, tmp_path / "missing", environ=env)
    assert "SMARTSCAN_STATIC_DIR" not in env


def test_configure_environment_respects_existing_db_url(tmp_path):
    env = {"SMARTSCAN_DB_URL": "sqlite:///custom.db"}
    agent.configure_environment(9000, tmp_path, None, environ=env)
    assert env["SMARTSCAN_DB_URL"] == "sqlite:///custom.db"


def _serve(body: bytes, status=200):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(status); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_already_running_detects_smartscan_health_only():
    ok = _serve(b'{"status":"ok"}'); other = _serve(b'{"hello":"world"}')
    try:
        assert agent.already_running(ok.server_address[1]) is True
        assert agent.already_running(other.server_address[1]) is False
        assert agent.already_running(local.find_free_port(0)) is False  # nothing listening
    finally:
        ok.shutdown(); other.shutdown()


def test_resolve_static_blocks_path_traversal(tmp_path):
    base = tmp_path / "dist"; (base / "assets").mkdir(parents=True)
    (base / "index.html").write_text("i"); (base / "assets" / "app.js").write_text("js")
    (tmp_path / "secret.txt").write_text("secret")
    assert resolve_static(base, "assets/app.js") == (base / "assets" / "app.js").resolve()
    assert resolve_static(base, "index.html") is not None
    for bad in ("../secret.txt", "assets/../../secret.txt", "/../secret.txt", "..%2fsecret.txt", "assets\\..\\..\\secret.txt",
                "a\x00b", "assets", "nope.js", str(tmp_path / "secret.txt")):
        assert resolve_static(base, bad) is None, bad
