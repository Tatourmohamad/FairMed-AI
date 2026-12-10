"""Local, stateless demonstration server. Start with python app.py."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from fairmed.model import AGES, FIELDS, SEXES, predict

ROOT = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/ui.js": ("ui.js", "text/javascript")}


def make_server(port=8765):
    model = json.loads((ROOT/"results/model.json").read_text("utf-8"))
    evidence = json.loads((ROOT/"results/experiment.json").read_text("utf-8"))
    evidence["schema"] = {"fields": FIELDS, "ages": AGES, "sexes": SEXES}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, data, media="application/json"):
            body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", media + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path in ASSETS:
                file, media = ASSETS[path]
                self.reply(200, (ROOT/"web"/file).read_bytes(), media)
            elif path == "/api/experiment":
                self.reply(200, evidence)
            elif path == "/api/health":
                self.reply(200, {"status": "ok", "model": model["method"]})
            else:
                self.reply(404, {"error": "Unknown route"})

        def do_POST(self):
            if self.path != "/api/predict":
                return self.reply(404, {"error": "Unknown route"})
            if self.headers.get_content_type() != "application/json":
                return self.reply(415, {"error": "JSON required"})
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 4096:
                    return self.reply(413, {"error": "Invalid request size"})
                record = json.loads(self.rfile.read(size))
                result = predict(model, record)
            except (TypeError, ValueError) as exc:
                return self.reply(400, {"error": str(exc)})
            self.reply(200, result)

        def log_message(self, format, *args):
            # Do not log user input or retain a prediction history.
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with make_server(args.port) as server:
        print(f"FairMed AI: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
