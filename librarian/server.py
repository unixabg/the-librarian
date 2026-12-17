"""A small web server: one page for people, one JSON API for other programs (or local-library)."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = (Path(__file__).parent / "page.html").read_text(encoding="utf-8")


def serve(librarian, host, port):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype="application/json"):
            data = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                return self._send(200, PAGE, "text/html")
            if self.path == "/api/status":
                docs, passages = librarian.shelf.count()
                return self._send(200, json.dumps({
                    "local_model": librarian.local.available(), "kiwix": librarian.kiwix.available(),
                    "kiwix_books": librarian.kiwix.books(), "shelf_documents": docs, "shelf_passages": passages,
                    "claude_enabled": librarian.claude.usable(), "queued_questions": len(librarian.files.queued()),
                    "profiles": list(librarian.cfg["profiles"]), "counters": librarian.files.counters()}))
            return self._send(404, '{"error":"not found"}')

        def do_POST(self):
            if self.path != "/api/ask":
                return self._send(404, '{"error":"not found"}')
            try:
                length = min(int(self.headers.get("Content-Length", 0)), 20000)
                body = json.loads(self.rfile.read(length) or b"{}")
                q = str(body.get("question", "")).strip()
                if not q:
                    return self._send(400, '{"error":"question is required"}')
                return self._send(200, json.dumps(librarian.ask(q, body.get("profile"))))
            except Exception as e:
                return self._send(500, json.dumps({"error": f"{e.__class__.__name__}: {e}"}))

        def log_message(self, fmt, *args):  # no question text in logs
            pass

    print(f"The Librarian is open at http://{host}:{port}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
