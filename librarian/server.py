"""A small web server: one page for people, and APIs for other programs.

  POST /api/ask               full answer with sources and trail (JSON)
  GET  /api/status            what is connected
  GET  /api/speak?q=...       short spoken-style answer, for voice front ends such as akin-assistant
                              (akin "Custom URL" provider: http://HOST:PORT/api/speak?q={query}, field: answer)
  POST /v1/chat/completions   OpenAI-compatible, so any chat front end (akin's "Local AI" provider,
  GET  /v1/models             local-library, Open WebUI...) can use the Librarian as if it were a model.
                              model "librarian" = written answer + trail; any other = spoken style
"""
import json
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .voice import to_speech

PAGE = (Path(__file__).parent / "page.html").read_text(encoding="utf-8")


def serve(librarian, host, port):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype="application/json"):
            data = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            if self.path.startswith(("/api/", "/v1/")):
                # Voice and chat front ends are usually served from another port or machine.
                self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(data)

        def do_OPTIONS(self):  # CORS preflight for browser front ends
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "content-type, authorization")
            self.send_header("Access-Control-Max-Age", "86400")
            self.end_headers()

        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            if url.path == "/api/speak":
                qs = urllib.parse.parse_qs(url.query)
                q = (qs.get("q") or [""])[0].strip()[:1000]
                if not q:
                    return self._send(400, '{"error":"q is required"}')
                res = librarian.ask(q, (qs.get("profile") or [None])[0])
                return self._send(200, json.dumps({"answer": to_speech(res), "status": res["status"],
                                                   "route": res["route"], "trail": res["trail"],
                                                   "sources": res["sources"]}))
            if url.path == "/v1/models":
                return self._send(200, json.dumps({"object": "list", "data": [
                    {"id": "librarian", "object": "model", "owned_by": "local"},
                    {"id": "librarian-voice", "object": "model", "owned_by": "local"}]}))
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
            if self.path.rstrip("/") == "/v1/chat/completions":
                return self._chat()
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

        def _chat(self):
            """OpenAI-compatible: the last user message is the question. Earlier turns are ignored,
            because every answer must stand on its own sources."""
            try:
                length = min(int(self.headers.get("Content-Length", 0)), 200000)
                body = json.loads(self.rfile.read(length) or b"{}")
                msgs = [m for m in body.get("messages", []) if m.get("role") == "user"]
                content = msgs[-1]["content"] if msgs else ""
                if isinstance(content, list):  # [{"type":"text","text":...}]
                    content = " ".join(c.get("text", "") for c in content if isinstance(c, dict))
                q = str(content).strip()[:1000]
                if not q:
                    return self._send(400, '{"error":"no user message"}')
                res = librarian.ask(q, body.get("profile") or body.get("user"))
                # "librarian" = written answer with citations and trail (chat apps);
                # anything else, including akin's default, = short spoken-style answer.
                text = res["answer"] + "\n\n" + res["trail"] if body.get("model") == "librarian" \
                    else to_speech(res)
                return self._send(200, json.dumps({
                    "id": f"librarian-{int(time.time() * 1000)}", "object": "chat.completion",
                    "created": int(time.time()), "model": "librarian",
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": text}}],
                    "librarian": {"status": res["status"], "route": res["route"], "trail": res["trail"],
                                  "sources": res["sources"]}}))
            except Exception as e:
                return self._send(500, json.dumps({"error": f"{e.__class__.__name__}: {e}"}))

        def log_message(self, fmt, *args):  # no question text in logs
            pass

    print(f"The Librarian is open at http://{host}:{port}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
