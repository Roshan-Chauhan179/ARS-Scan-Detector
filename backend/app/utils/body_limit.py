"""ASGI middleware enforcing a request body limit by counting bytes actually received.

Content-Length is checked early when valid, but is never the only protection: chunked uploads
and lying headers are caught by the running byte count.
"""
import json

class _TooLarge(Exception):
    pass

class BodyLimit:
    def __init__(self, app, max_bytes: int, path_limits: dict | None = None):
        """path_limits: {"/api/uploads": bytes} raises the limit for those paths only; everything else keeps max_bytes."""
        self.app, self.default_max, self.path_limits = app, max_bytes, path_limits or {}
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = False
        path = scope.get("path", "")
        limit = next((v for k, v in self.path_limits.items() if path == k or path.startswith(k + "/")), self.default_max)

        async def tracking_send(msg):
            nonlocal started
            if msg["type"] == "http.response.start":
                started = True
            await send(msg)

        async def reject(status, message):
            body = json.dumps({"error": {"code": status, "message": message}}).encode()
            await send({"type": "http.response.start", "status": status,
                        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
            await send({"type": "http.response.body", "body": body})

        for k, v in scope.get("headers", []):
            if k == b"content-length":
                try:
                    n = int(v)
                except ValueError:
                    return await reject(400, "Invalid Content-Length")
                if n < 0:
                    return await reject(400, "Invalid Content-Length")
                if n > limit:
                    return await reject(413, "Request body too large")

        seen = 0

        async def limited_receive():
            nonlocal seen
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > limit:
                    raise _TooLarge()
            return msg

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _TooLarge:
            if not started:
                await reject(413, "Request body too large")
