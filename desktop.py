"""Local desktop edition. Python standard library only."""

import argparse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "frontend"
HOST = "127.0.0.1"
PORT = 8765
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".png": "image/png",
    ".webp": "image/webp",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}
FILES = frozenset(
    "index.html reader.html desk.html desk.css desk.js desk-core.js app.js search.js search-index.json epictetus-index.json seneca-index.json device.js vault.js portrait.js portraits.webp history.js memory.js reader-data.js reader.js "
    "notes.css notes.js fonts.css serif-tc.woff2 serif-latin.woff2 serif-marks.woff2 serif-license.txt style.css reader.css marcus.png icon-192.png".split()
)


class Desktop(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.headers.get("Host") != f"{HOST}:{self.server.server_port}":
            return self.send_error(403)
        name = self.path.partition("?")[0].removeprefix("/") or "index.html"
        if name == "runtime.js":
            data = b"window.staticEdition = true; window.desktopEdition = true;"
        elif name in FILES:
            data = (ROOT / name).read_bytes()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", TYPES[Path(name).suffix])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        server = ThreadingHTTPServer((HOST, PORT), Desktop)
    except OSError as exc:
        raise SystemExit(f"無法使用連接埠 {PORT}，請確認是否已開啟電腦版。{exc}") from exc
    with server:
        url = f"http://{HOST}:{PORT}/"
        print(f"哲人殿堂  {url}  按 Ctrl+C 結束", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
