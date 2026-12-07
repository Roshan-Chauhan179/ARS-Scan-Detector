"""API-level security checks (need the full backend stack, like the other API tests)."""

def test_security_headers_on_api_and_error_responses(env):
    for r in (env.c.get("/api/health"), env.c.get("/api/scans/999")):  # success and 404
        assert r.headers["x-frame-options"] == "DENY"
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["content-security-policy"] == "frame-ancestors 'none'"
        assert r.headers["referrer-policy"] == "no-referrer"
        assert r.headers["cache-control"] == "no-store"

def test_security_headers_on_rejected_origin(env):
    r = env.c.get("/api/health", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.headers["x-frame-options"] == "DENY"

def test_security_headers_on_rejected_token(tmp_path):
    from fastapi.testclient import TestClient
    from app.config import Config
    from app.main import create_app
    app = create_app(Config(database_url=f"sqlite:///{tmp_path / 't.db'}", api_token="tok"), auto_create=True)
    with TestClient(app, base_url="http://localhost") as c:
        r = c.get("/api/scans")
        assert r.status_code == 401 and r.headers["x-frame-options"] == "DENY"

def test_error_responses_do_not_leak_internals(env):
    r = env.c.get("/api/scans/999")
    assert r.status_code == 404 and "Traceback" not in r.text and "sqlalchemy" not in r.text.lower()
