import asyncio
from app.utils.body_limit import BodyLimit

async def _drive(headers, chunks, max_bytes=10, path_limits=None, path="/"):
    sent, consumed = [], []
    async def inner(scope, receive, send):
        while True:
            m = await receive(); consumed.append(len(m.get("body", b"")))
            if not m.get("more_body"): break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})
    queue = [{"type": "http.request", "body": c, "more_body": i < len(chunks) - 1} for i, c in enumerate(chunks)]
    async def receive(): return queue.pop(0)
    async def send(m): sent.append(m)
    await BodyLimit(inner, max_bytes, path_limits)({"type": "http", "path": path, "headers": headers}, receive, send)
    return sent[0]["status"]

def run(*a, **k): return asyncio.run(_drive(*a, **k))

def test_small_body_passes(): assert run([(b"content-length", b"5")], [b"hello"]) == 200
def test_declared_oversize_rejected(): assert run([(b"content-length", b"999")], [b"x"]) == 413
def test_invalid_content_length_rejected(): assert run([(b"content-length", b"abc")], [b"x"]) == 400
def test_negative_content_length_rejected(): assert run([(b"content-length", b"-1")], [b"x"]) == 400
def test_missing_content_length_chunked_oversize_rejected(): assert run([], [b"123456", b"789012"]) == 413
def test_lying_content_length_oversize_rejected(): assert run([(b"content-length", b"3")], [b"123456", b"789012"]) == 413
def test_missing_content_length_small_passes(): assert run([], [b"123", b"456"]) == 200

def test_path_limit_raises_limit_only_for_that_path():
    lim = {"/api/uploads": 1000}
    assert run([(b"content-length", b"500")], [b"x" * 500], path_limits=lim, path="/api/uploads/batches/a/files") == 200
    assert run([(b"content-length", b"500")], [b"x" * 500], path_limits=lim, path="/api/scans") == 413
    assert run([(b"content-length", b"5000")], [b"x"], path_limits=lim, path="/api/uploads/batches/a/files") == 413
    assert run([], [b"x" * 600, b"x" * 600], path_limits=lim, path="/api/uploads/batches/a/files") == 413  # running count still applies
    assert run([(b"content-length", b"500")], [b"x" * 500], path_limits=lim, path="/api/uploadsX") == 413  # prefix match is exact
