#!/usr/bin/env python3
"""
SNS Agro Real-Time Summary & Payroll Dashboard — Cross-Platform HTTP Server.

Zero external dependencies (Python 3 standard library only).
Polls live Google Sheets in parallel via the authenticated `gsheets` CLI,
tracks changes via SHA-256 hashing, and serves the Dark Mode web dashboard.
"""

import argparse
import concurrent.futures
import datetime
import hashlib
import http.server
import json
import mimetypes
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path


APP_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = APP_ROOT / "config.json"
PUBLIC_DIR = APP_ROOT / "public"


def find_gsheets_cli() -> str:
    env_cli = os.environ.get("GSHEETS_CLI", "").strip()
    if env_cli and Path(env_cli).is_file():
        return env_cli

    which_cli = shutil.which("gsheets")
    if which_cli:
        return which_cli

    home = Path.home()
    candidates = [
        home / ".gemini" / "antigravity" / "bin" / "gsheets",
        home / ".gemini" / "antigravity" / "bin" / "gsheets.cmd",
        home / ".gemini" / "antigravity" / "bin" / "gsheets.exe",
    ]
    for cand in candidates:
        if cand.is_file():
            return str(cand)

    raise FileNotFoundError(
        "Could not find `gsheets` CLI. Checked $GSHEETS_CLI, PATH, and ~/.gemini/antigravity/bin/gsheets."
    )


def normalize_array_json(raw: str) -> str:
    if not raw or raw.strip() in ("", "null"):
        return "[]"
    trimmed = raw.strip()
    if not trimmed.startswith("["):
        idx = trimmed.find("[")
        if idx >= 0:
            trimmed = trimmed[idx:]
        else:
            raise ValueError(f"Unexpected gsheets output (not a JSON array): {trimmed[:120]}")
    # Validate JSON structure
    json.loads(trimmed)
    return trimmed


class SnsAgroSyncEngine:
    def __init__(self, gsheets_cli: str, config: dict, poll_seconds: int):
        self.gsheets_cli = gsheets_cli
        sheets = config["spreadsheets"]
        self.entries_id = sheets["completedEntries"]["id"]
        self.entries_range = sheets["completedEntries"]["range"]
        self.job_types_id = sheets["jobTypes"]["id"]
        self.job_types_range = sheets["jobTypes"]["range"]
        self.upah_id = sheets["upah"]["id"]
        self.upah_range = sheets["upah"]["range"]

        self.poll_interval_seconds = max(5, poll_seconds) if poll_seconds > 0 else 0
        self._state_lock = threading.Lock()
        self._refresh_lock = threading.Lock()
        self._stop_event = threading.Event()

        self.version = 0
        self.last_hash = ""
        self.cached_payload_json = None
        self.synced_at = None
        self.sync_duration_ms = 0
        self.last_error = None
        self.is_syncing = False

    def _read_sheet_json(self, spreadsheet_id: str, sheet_range: str) -> str:
        cmd = [
            self.gsheets_cli,
            "readonly",
            "read",
            spreadsheet_id,
            sheet_range,
            "--value-render-option",
            "UNFORMATTED_VALUE",
            "--json",
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        stdout = (proc.stdout or "").strip()
        stderr = (proc.stderr or "").strip()
        if proc.returncode != 0:
            detail = stderr or stdout or f"exit code {proc.returncode}"
            raise RuntimeError(f"gsheets failed ({spreadsheet_id}): {detail}")
        return stdout

    def _build_envelope_json(
        self,
        version: int,
        data_hash: str,
        synced_at,
        sync_duration_ms: int,
        poll_seconds: int,
        status: str,
        error,
        entries_json: str,
        job_types_json: str,
        upah_json: str,
    ) -> str:
        meta = json.dumps(
            {
                "completedEntriesId": self.entries_id,
                "jobTypesId": self.job_types_id,
                "upahId": self.upah_id,
            }
        )
        return (
            "{"
            f'"version":{version},'
            f'"hash":{json.dumps(data_hash)},'
            f'"syncedAt":{json.dumps(synced_at)},'
            f'"syncDurationMs":{sync_duration_ms},'
            f'"pollIntervalSeconds":{poll_seconds},'
            f'"status":{json.dumps(status)},'
            f'"error":{json.dumps(error)},'
            f'"meta":{meta},'
            '"sheets":{'
            f'"completedEntries":{entries_json},'
            f'"jobTypes":{job_types_json},'
            f'"upah":{upah_json}'
            "}"
            "}"
        )

    def refresh_now(self) -> str:
        with self._refresh_lock:
            start = time.monotonic()
            with self._state_lock:
                self.is_syncing = True

            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                    f_entries = pool.submit(self._read_sheet_json, self.entries_id, self.entries_range)
                    f_jobs = pool.submit(self._read_sheet_json, self.job_types_id, self.job_types_range)
                    f_upah = pool.submit(self._read_sheet_json, self.upah_id, self.upah_range)

                    entries_json = normalize_array_json(f_entries.result())
                    job_types_json = normalize_array_json(f_jobs.result())
                    upah_json = normalize_array_json(f_upah.result())

                combined = f"{entries_json}|{job_types_json}|{upah_json}"
                data_hash = hashlib.sha256(combined.encode("utf-8")).hexdigest()
                duration_ms = int((time.monotonic() - start) * 1000)
                now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")

                changed = False
                with self._state_lock:
                    if data_hash != self.last_hash or self.cached_payload_json is None:
                        self.version += 1
                        self.last_hash = data_hash
                        changed = True
                    self.synced_at = now_iso
                    self.sync_duration_ms = duration_ms
                    self.last_error = None
                    self.cached_payload_json = self._build_envelope_json(
                        self.version,
                        self.last_hash,
                        self.synced_at,
                        self.sync_duration_ms,
                        self.poll_interval_seconds,
                        "ok",
                        None,
                        entries_json,
                        job_types_json,
                        upah_json,
                    )
                    version = self.version
                    payload = self.cached_payload_json

                ts = datetime.datetime.now().strftime("%H:%M:%S")
                print(
                    f"[Sync] {ts} | v{version} | {duration_ms}ms | {'UPDATED' if changed else 'no changes'}",
                    flush=True,
                )
                return payload
            except Exception as exc:
                duration_ms = int((time.monotonic() - start) * 1000)
                err_msg = str(exc)
                print(f"[Sync Error] {err_msg}", flush=True)
                with self._state_lock:
                    self.last_error = err_msg
                    if self.cached_payload_json is None:
                        self.cached_payload_json = self._build_envelope_json(
                            self.version,
                            self.last_hash,
                            self.synced_at,
                            duration_ms,
                            self.poll_interval_seconds,
                            "error",
                            err_msg,
                            "[]",
                            "[]",
                            "[]",
                        )
                    return self.cached_payload_json
            finally:
                with self._state_lock:
                    self.is_syncing = False

    def start_background_polling(self) -> threading.Thread:
        def _loop():
            while not self._stop_event.is_set():
                with self._state_lock:
                    delay = self.poll_interval_seconds
                if delay <= 0:
                    self._stop_event.wait(2.0)
                    continue
                if self._stop_event.wait(delay):
                    break
                with self._state_lock:
                    if self.poll_interval_seconds <= 0:
                        continue
                self.refresh_now()

        thread = threading.Thread(target=_loop, daemon=True, name="gsheets-poller")
        thread.start()
        return thread

    def stop(self):
        self._stop_event.set()

    def get_health_json(self) -> str:
        with self._state_lock:
            return json.dumps(
                {
                    "ok": True,
                    "version": self.version,
                    "syncedAt": self.synced_at,
                    "isSyncing": self.is_syncing,
                    "pollIntervalSeconds": self.poll_interval_seconds,
                    "lastError": self.last_error,
                }
            )

    def get_data_json(self) -> str:
        with self._state_lock:
            payload = self.cached_payload_json
            err = self.last_error
            synced_at = self.synced_at
            version = self.version
            poll_sec = self.poll_interval_seconds

        if payload is None:
            return self.refresh_now()

        if err is not None:
            return (
                "{"
                f'"version":{version},'
                f'"syncedAt":{json.dumps(synced_at)},'
                f'"pollIntervalSeconds":{poll_sec},'
                '"status":"degraded",'
                f'"error":{json.dumps(err)},'
                f'"cached":{payload}'
                "}"
            )
        return payload

    def set_poll_interval(self, seconds: int) -> int:
        if seconds != 0:
            seconds = max(5, min(300, seconds))
        with self._state_lock:
            self.poll_interval_seconds = seconds
        print(
            f"[Config] Poll interval updated to {'PAUSED' if seconds == 0 else f'{seconds}s'}",
            flush=True,
        )
        return seconds


def make_handler(engine: SnsAgroSyncEngine, public_dir: Path):
    root_resolved = public_dir.resolve()

    class DashboardHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            # Keep console logs clean (sync logs are printed by SnsAgroSyncEngine)
            pass

        def _send_json(self, status_code: int, body: str):
            data = (body or "{}").encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _serve_static(self, url_path: str):
            rel = "/index.html" if url_path in ("", "/") else url_path
            rel_clean = rel.lstrip("/")
            if ".." in Path(rel_clean).parts:
                self.send_error(403, "Forbidden")
                return

            target = (root_resolved / rel_clean).resolve()
            try:
                target.relative_to(root_resolved)
            except ValueError:
                self.send_error(403, "Forbidden")
                return

            if not target.is_file():
                self.send_error(404, "Not Found")
                return

            content_type, _ = mimetypes.guess_type(str(target))
            if not content_type:
                content_type = "application/octet-stream"
            if content_type.startswith("text/") or content_type in (
                "application/javascript",
                "application/json",
            ):
                content_type = f"{content_type}; charset=utf-8"

            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/api/health":
                self._send_json(200, engine.get_health_json())
                return
            if path == "/api/data":
                self._send_json(200, engine.get_data_json())
                return
            if path == "/api/refresh":
                self._send_json(200, engine.refresh_now())
                return

            self._serve_static(path)

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/api/refresh":
                self._send_json(200, engine.refresh_now())
                return
            if path == "/api/config":
                qs = urllib.parse.parse_qs(parsed.query)
                raw_val = (qs.get("pollIntervalSeconds") or [None])[0]
                try:
                    val = int(raw_val)
                except (TypeError, ValueError):
                    self._send_json(400, '{"ok":false,"error":"Invalid pollIntervalSeconds"}')
                    return
                updated = engine.set_poll_interval(val)
                self._send_json(200, json.dumps({"ok": True, "pollIntervalSeconds": updated}))
                return

            self.send_error(404, "Not Found")

    return DashboardHandler


class ReusableThreadingHTTPServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True


def main():
    parser = argparse.ArgumentParser(description="SNS Agro Real-Time Dashboard Server")
    parser.add_argument("--port", type=int, default=0, help="HTTP port (default from config.json or 8765)")
    parser.add_argument("--poll-seconds", type=int, default=0, help="Poll interval in seconds")
    parser.add_argument("--open-browser", action="store_true", help="Open dashboard URL automatically")
    args = parser.parse_args()

    if not CONFIG_PATH.is_file():
        print(
            f"Error: Missing config.json at {CONFIG_PATH}. Copy config.example.json to config.json and fill in your Google Spreadsheet IDs.",
            file=sys.stderr,
        )
        sys.exit(1)

    with CONFIG_PATH.open("r", encoding="utf-8") as fh:
        config = json.load(fh)

    port = args.port or int(config.get("port") or 8765)
    poll_seconds = args.poll_seconds or int(config.get("pollIntervalSeconds") or 15)
    if poll_seconds < 5:
        poll_seconds = 15

    gsheets_cli = find_gsheets_cli()
    engine = SnsAgroSyncEngine(gsheets_cli, config, poll_seconds)

    url = f"http://127.0.0.1:{port}/"
    print("=" * 60, flush=True)
    print("  SNS Agro Real-Time Summary & Payroll Dashboard (Dark Mode)", flush=True)
    print(f"  URL:   {url}", flush=True)
    print(f"  Sync:  Every {poll_seconds}s from live Google Sheets", flush=True)
    print(f"  CLI:   {gsheets_cli}", flush=True)
    print("  Press Ctrl+C to stop.", flush=True)
    print("=" * 60, flush=True)

    print("[Sync] Performing initial live sync from Google Sheets...", flush=True)
    engine.refresh_now()
    engine.start_background_polling()

    handler = make_handler(engine, PUBLIC_DIR)
    server = ReusableThreadingHTTPServer(("127.0.0.1", port), handler)

    if args.open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down dashboard server...", flush=True)
    finally:
        engine.stop()
        server.server_close()


if __name__ == "__main__":
    main()
