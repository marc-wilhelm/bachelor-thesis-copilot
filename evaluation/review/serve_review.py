"""Serviert die Review-Seite lokal und speichert Bewertungen in den Lauf-Ordner.

Eine file://-Seite kann nicht auf die Platte schreiben; der Server nimmt deshalb
einen POST entgegen und schreibt die Bewertungen überschreibend in den Lauf-Ordner.
"""

from __future__ import annotations

import argparse
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

_REVIEW_DIR = Path(__file__).resolve().parent
_EVAL_DIR = _REVIEW_DIR.parent
_HARNESS = _EVAL_DIR / "harness"
if str(_HARNESS) not in sys.path:
    sys.path.insert(0, str(_HARNESS))

import runlog  # noqa: E402
from build_review import build_html  # noqa: E402


def _make_handler(run_id: str, html: str):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: str, ctype: str = "text/plain; charset=utf-8") -> None:
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            if self.path in ("/", "/index.html", "/review.html"):
                self._send(200, html, "text/html; charset=utf-8")
            else:
                self._send(404, "not found")

        def do_POST(self):  # noqa: N802
            if self.path == "/save":
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length).decode("utf-8")
                out = runlog.human_jsonl(run_id)
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(body, encoding="utf-8")  # überschreiben, nie eine (1)-Kopie
                print(f"  gespeichert -> {out}")
                self._send(200, str(out))
            else:
                self._send(404, "not found")

        def log_message(self, *args):  # Request-Logging unterdrücken
            pass

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Serve the expert-review page and save scores into the run folder."
    )
    parser.add_argument("--run-id", required=True, help="Run id; reads runs/<run-id>/<run-id>.jsonl.")
    parser.add_argument("--port", type=int, default=0, help="Port (default 0 = pick a free one).")
    parser.add_argument("--no-open", action="store_true", help="Do not open the browser automatically.")
    args = parser.parse_args()

    try:
        html = build_html(args.run_id)
    except FileNotFoundError as exc:
        print(exc)
        return 1

    server = HTTPServer(("127.0.0.1", args.port), _make_handler(args.run_id, html))
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"Review-Server für '{args.run_id}' läuft auf {url}")
    print(f"  Speichern schreibt nach: {runlog.human_jsonl(args.run_id)}")
    print("  Beenden mit Strg+C.")
    if not args.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer beendet.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
