from http.server import BaseHTTPRequestHandler, HTTPServer
import json

STATE = {"healthy": True}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            code = 200 if STATE["healthy"] else 500
            body = {"status": "ok" if STATE["healthy"] else "error", "service": "dummy-web"}
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"AppControl Dummy Web Running")

    def do_POST(self):
        if self.path == "/toggle-fail":
            STATE["healthy"] = not STATE["healthy"]
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(STATE).encode())
            return
        self.send_response(404)
        self.end_headers()


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
