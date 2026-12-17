"""Private probe for the isolated disk exercise; reuses the real filesystem collector."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from app.monitoring import SystemCollector
from prometheus_client import CollectorRegistry, generate_latest

registry = CollectorRegistry()
registry.register(SystemCollector())

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/metrics':
            self.send_error(404)
            return
        body = generate_latest(registry)
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain; version=0.0.4')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

HTTPServer(('0.0.0.0', 9101), Handler).serve_forever()
