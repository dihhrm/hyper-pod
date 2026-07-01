"""Servidor HTTP mínimo (stdlib) para o dashboard. Sem framework.

Rotas:  GET /            -> dashboard.html
        GET /api/state   -> snapshot do estado do engine (JSON)
"""
import json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))

def make_handler(engine):
    class H(BaseHTTPRequestHandler):
        def log_message(self, format, *args): pass  # silencia o log ruidoso padrão
        def _send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            if self.path == "/api/state":
                self._send(200, json.dumps(engine.snapshot()).encode(), "application/json")
            elif self.path in ("/", "/index.html"):
                with open(os.path.join(HERE, "dashboard.html"), "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            else:
                self._send(404, b"not found", "text/plain")
    return H

def serve(engine, port):
    httpd = ThreadingHTTPServer(("0.0.0.0", port), make_handler(engine))
    print(f"[dashboard] http://localhost:{port}", flush=True)
    httpd.serve_forever()
