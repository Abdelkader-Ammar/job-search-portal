"""Khedma local server: serves the page in app/ and a small JSON API over the live data.

    python serve.py                  # http://127.0.0.1:8000, refresh every 45 min
    python serve.py --port 8080 --interval 30
    python serve.py --no-refresh     # serve the current data only (no scraping)

API:
    GET /api/jobs              {"jobs": [record, ...], "updated": iso}
    GET /api/status            {"running", "last", "next_at", "interval_min", "seq", "model", "total", "refresh"}
    GET /api/arrivals?after=N  {"seq": n, "items": [{...record, "seq", "arrived_at", "probs"}]}
"""
import argparse
import json
import threading
from datetime import datetime, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pandas as pd

import pipeline
from pipeline import DEFAULT_PATHS, Paths

ROOT = Path(__file__).resolve().parent
APP_DIR = ROOT / "app"
WINNER_JSON = ROOT / "models" / "winner.json"
FIRST_RUN_DELAY_S = 20
EXCERPT_LEN = 420


def _now() -> datetime:
    return datetime.now().replace(microsecond=0)


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="seconds") if dt else None


def _to_float(value) -> float:
    try:
        return float(value) if value not in ("", None) else 0.0
    except (TypeError, ValueError):
        return 0.0


def job_record(row: dict) -> dict:
    """Compact record with the short keys the page uses."""
    desc = row.get("description", "") or ""
    return {
        "i": row.get("id", ""),
        "t": row.get("title", ""),
        "c": row.get("company", ""),
        "l": row.get("location", ""),
        "s": row.get("source", ""),
        "k": row.get("contract_type", ""),
        "p": row.get("salary", ""),
        "d": row.get("date_posted", ""),
        "u": row.get("url", ""),
        "g": row.get("category", ""),
        "f": _to_float(row.get("confidence", "")),
        "D": desc,
        "x": desc[:EXCERPT_LEN],
    }


def model_name(path: Path = WINNER_JSON) -> str:
    """Short name of B's winning model, from models/winner.json; "unknown" if unreadable."""
    try:
        info = json.loads(Path(path).read_text(encoding="utf-8"))
        name = info.get("model_name") or info.get("type")
        return str(name) if name else "unknown"
    except (OSError, ValueError, AttributeError):
        return "unknown"


def _dumps(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


class State:
    """Shared server state. The data snapshot is replaced as a whole on reload()."""

    def __init__(self, paths: Paths = DEFAULT_PATHS, refresh: bool = True, interval_min: int = 45):
        self.paths = paths
        self.refresh = refresh
        self.interval_min = interval_min
        self.lock = threading.Lock()
        self.status = {"running": False, "last": None, "next_at": None}
        self.jobs: list[dict] = []
        self.by_id: dict[str, dict] = {}
        self.arrivals: dict = {"seq": 0, "items": []}
        self.jobs_bytes: bytes = _dumps({"jobs": [], "updated": None})
        self.model = model_name()
        self._stop = threading.Event()
        self.reload()

    # -- data -----------------------------------------------------------------
    def reload(self) -> None:
        """Re-read the classified CSV and the arrivals log, then swap them in."""
        try:
            df = pd.read_csv(self.paths.classified_csv, dtype=str, keep_default_na=False)
            jobs = [job_record(r) for r in df.to_dict("records")]
            updated = datetime.fromtimestamp(self.paths.classified_csv.stat().st_mtime)
        except (OSError, ValueError, pd.errors.ParserError):
            with self.lock:  # keep the last good data
                jobs, updated = self.jobs, None
        arrivals = pipeline._load_arrivals(self.paths.arrivals_json) or {"seq": 0, "items": []}
        by_id = {j["i"]: j for j in jobs}
        jobs_bytes = _dumps({"jobs": jobs, "updated": _iso(updated.replace(microsecond=0)
                                                            if updated else _now())})
        model = model_name()
        with self.lock:
            self.jobs, self.by_id, self.arrivals = jobs, by_id, arrivals
            self.jobs_bytes, self.model = jobs_bytes, model

    def arrivals_after(self, after: int) -> dict:
        with self.lock:
            by_id, arrivals = self.by_id, self.arrivals
        items = []
        for it in arrivals["items"]:
            try:
                seq = int(it["seq"])
            except (KeyError, TypeError, ValueError):
                continue
            rec = by_id.get(it.get("id"))
            if seq > after and rec is not None:
                items.append({**rec, "seq": seq, "arrived_at": it.get("arrived_at"),
                              "probs": it.get("probs")})
        return {"seq": arrivals["seq"], "items": items}

    def status_payload(self) -> dict:
        with self.lock:
            return {
                "running": self.status["running"],
                "last": self.status["last"],
                "next_at": self.status["next_at"],
                "interval_min": self.interval_min,
                "seq": self.arrivals["seq"],
                "model": self.model,
                "total": len(self.jobs),
                "refresh": self.refresh,
            }

    # -- background refresh ---------------------------------------------------
    def run_refresh(self) -> None:
        """One pipeline pass; never raises."""
        with self.lock:
            self.status["running"] = True
            self.status["next_at"] = None
        try:
            last = pipeline.run_once(refresh=self.refresh, paths=self.paths)
        except (Exception, SystemExit) as e:  # run_once should not raise; keep the loop alive anyway
            last = {"ok": False, "new_by_site": {}, "added": 0, "removed": 0,
                    "total": len(self.jobs), "error": str(e) or type(e).__name__,
                    "finished_at": _iso(_now()), "warnings": []}
        try:
            self.reload()
        except Exception as e:
            last = {**last, "ok": False, "error": f"reload failed: {e}"}
        with self.lock:
            self.status["last"] = last
            self.status["running"] = False

    def _loop(self) -> None:
        delay = FIRST_RUN_DELAY_S
        while True:
            with self.lock:
                self.status["next_at"] = _iso(_now() + timedelta(seconds=delay))
            if self._stop.wait(delay):
                return
            self.run_refresh()
            delay = max(1, self.interval_min) * 60

    def start(self) -> threading.Thread:
        t = threading.Thread(target=self._loop, name="khedma-refresh", daemon=True)
        t.start()
        return t

    def stop(self) -> None:
        self._stop.set()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, state: State, **kwargs):
        self.state = state
        super().__init__(*args, **kwargs)

    def log_message(self, format, *args):  # quiet: no per-request lines
        pass

    def list_directory(self, path):  # no directory listings
        self.send_error(404, "Not found")
        return None

    def _send_json(self, body: bytes, code: int = 200) -> None:
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/api/jobs":
            with self.state.lock:
                body = self.state.jobs_bytes
            return self._send_json(body)
        if url.path == "/api/status":
            return self._send_json(_dumps(self.state.status_payload()))
        if url.path == "/api/arrivals":
            raw = parse_qs(url.query).get("after", ["0"])[0]
            try:
                after = int(raw)
            except ValueError:
                after = 0
            return self._send_json(_dumps(self.state.arrivals_after(after)))
        if url.path.startswith("/api/"):
            return self.send_error(404, "Not found")
        return super().do_GET()


def make_server(port: int, paths: Paths = DEFAULT_PATHS, refresh: bool = True,
                interval_min: int = 45, host: str = "127.0.0.1") -> tuple[ThreadingHTTPServer, State]:
    state = State(paths, refresh, interval_min)
    handler = partial(Handler, state=state, directory=str(APP_DIR))
    httpd = ThreadingHTTPServer((host, port), handler)
    httpd.daemon_threads = True
    if refresh:
        state.start()
    return httpd, state


def _minutes(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1 minute, got {value}")
    return value


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--interval", type=_minutes, default=45, metavar="MIN", help="minutes between refreshes")
    p.add_argument("--no-refresh", action="store_true", help="serve the current data only (no scraping)")
    args = p.parse_args(argv)

    httpd, state = make_server(args.port, refresh=not args.no_refresh, interval_min=args.interval)
    host, port = httpd.server_address[:2]
    mode = f"refresh every {args.interval} min" if state.refresh else "refresh off"
    print(f"Khedma on http://{host}:{port}  ({mode})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        state.stop()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
