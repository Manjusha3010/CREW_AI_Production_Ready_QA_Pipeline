"""
Lightweight web UI for the CrewAI QA Pipeline.
Run: python ui/app.py
"""
from __future__ import annotations

import json
import mimetypes
import socket
import sys
import threading
import traceback
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

UI_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = UI_DIR.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Lightweight imports only — crew.py (CrewAI) is loaded lazily on pipeline run.
from output_utils import (  # noqa: E402
    OUTPUT_DIR,
    get_ticket_output_dir,
    parse_jira_ids,
    summarize_ticket_output,
)
from console_utils import configure_console_encoding  # noqa: E402

configure_console_encoding()

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MAX_PORT_TRIES = 10

_job_lock = threading.Lock()
_job_state: dict = {
    "running": False,
    "ticket_ids": [],
    "current_ticket": None,
    "completed": [],
    "failed": [],
    "logs": [],
    "summaries": [],
}


def _append_log(message: str) -> None:
    with _job_lock:
        _job_state["logs"].append(message.rstrip())


def _run_pipeline(ticket_ids: list[str]) -> None:
    with _job_lock:
        _job_state["running"] = True
        _job_state["ticket_ids"] = ticket_ids
        _job_state["current_ticket"] = None
        _job_state["completed"] = []
        _job_state["failed"] = []
        _job_state["logs"] = []
        _job_state["summaries"] = []

    try:
        _append_log("Loading CrewAI pipeline (first run may take ~30s)...")
        from crew import run_crew_batch  # noqa: WPS433 — intentional lazy import

        for ticket_id in ticket_ids:
            with _job_lock:
                _job_state["current_ticket"] = ticket_id
            _append_log(f"Starting pipeline for {ticket_id}...")

            try:
                payload = run_crew_batch([ticket_id], log_fn=_append_log)
                summary = payload[0]["summary"]
                with _job_lock:
                    _job_state["completed"].append(ticket_id)
                    _job_state["summaries"].append(summary)
                _append_log(f"Finished {ticket_id}")
            except Exception as exc:  # noqa: BLE001
                with _job_lock:
                    _job_state["failed"].append(
                        {"ticket_id": ticket_id, "error": str(exc)}
                    )
                _append_log(f"ERROR on {ticket_id}: {exc}")
                _append_log(traceback.format_exc())

        _append_log("All jobs finished.")
    finally:
        with _job_lock:
            _job_state["running"] = False
            _job_state["current_ticket"] = None


class PipelineUIHandler(BaseHTTPRequestHandler):
    server_version = "QAPipelineUI/1.0"

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return

    def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8") or "{}")

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        route = parsed.path

        if route in ("/", "/index.html"):
            return self._serve_file(UI_DIR / "index.html", "text/html; charset=utf-8")

        if route == "/api/health":
            return self._send_json({"status": "ok"})

        if route == "/api/status":
            with _job_lock:
                return self._send_json(dict(_job_state))

        if route == "/api/outputs":
            summaries = []
            if OUTPUT_DIR.exists():
                for ticket_dir in sorted(OUTPUT_DIR.iterdir()):
                    if ticket_dir.is_dir():
                        summaries.append(summarize_ticket_output(ticket_dir.name))
            return self._send_json({"summaries": summaries})

        if route.startswith("/api/download"):
            params = parse_qs(parsed.query)
            ticket = (params.get("ticket") or [""])[0].strip().upper()
            rel_file = (params.get("file") or [""])[0]
            if not ticket or not rel_file:
                return self._send_json(
                    {"error": "ticket and file query params required"},
                    HTTPStatus.BAD_REQUEST,
                )
            target = get_ticket_output_dir(ticket) / rel_file
            if not target.exists() or not target.is_file():
                return self._send_json({"error": "file not found"}, HTTPStatus.NOT_FOUND)
            resolved = target.resolve()
            ticket_root = get_ticket_output_dir(ticket).resolve()
            if ticket_root not in resolved.parents and resolved != ticket_root:
                return self._send_json({"error": "invalid path"}, HTTPStatus.FORBIDDEN)
            mime, _ = mimetypes.guess_type(str(target))
            return self._serve_file(
                target, mime or "application/octet-stream", download_name=target.name
            )

        if route.startswith("/static/"):
            rel = route.removeprefix("/static/")
            return self._serve_file(UI_DIR / "static" / rel)

        self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)

        if parsed.path != "/api/run":
            return self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)

        with _job_lock:
            if _job_state["running"]:
                return self._send_json(
                    {"error": "A pipeline run is already in progress."},
                    HTTPStatus.CONFLICT,
                )

        body = self._read_json_body()
        raw_ids = body.get("jira_ids", "")
        ticket_ids = parse_jira_ids(
            raw_ids if isinstance(raw_ids, str) else " ".join(raw_ids)
        )

        if not ticket_ids:
            return self._send_json(
                {"error": "Provide at least one Jira ID (e.g. QA-13, QA-14)."},
                HTTPStatus.BAD_REQUEST,
            )

        thread = threading.Thread(target=_run_pipeline, args=(ticket_ids,), daemon=True)
        thread.start()

        return self._send_json(
            {
                "message": "Pipeline started.",
                "ticket_ids": ticket_ids,
            }
        )

    def _serve_file(
        self,
        path: Path,
        content_type: str,
        download_name: str | None = None,
    ) -> None:
        if not path.exists() or not path.is_file():
            self._send_json({"error": "file not found"}, HTTPStatus.NOT_FOUND)
            return

        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if download_name:
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{download_name}"',
            )
        self.end_headers()
        self.wfile.write(data)


def _port_is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((HOST, port))
        except OSError:
            return False
    return True


def _pick_port() -> int:
    for offset in range(MAX_PORT_TRIES):
        port = DEFAULT_PORT + offset
        if _port_is_free(port):
            return port
    raise RuntimeError(
        f"No free port found between {DEFAULT_PORT} and "
        f"{DEFAULT_PORT + MAX_PORT_TRIES - 1}"
    )


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    port = _pick_port()
    server = ThreadingHTTPServer((HOST, port), PipelineUIHandler)
    url = f"http://{HOST}:{port}"

    print(f"QA Pipeline UI running at {url}", flush=True)
    print("Keep this terminal open while using the UI.", flush=True)
    print("Press Ctrl+C to stop.", flush=True)

    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001
        pass

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down UI server.", flush=True)
        server.shutdown()


if __name__ == "__main__":
    main()
