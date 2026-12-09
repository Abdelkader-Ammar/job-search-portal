"""Khedma live-arrival demo: serve COPIES of the data, then make a few offers "arrive" on cue.

    .venv/bin/python tools/demo_arrivals.py                      # http://127.0.0.1:8001, 3 offers after 45 s
    .venv/bin/python tools/demo_arrivals.py --delay 20 --count 5

Use it when the job sites have nothing new during a demo. Open the page right away and keep it open.

1. copies data/processed/jobs.csv and jobs_classified.csv into data/live/demo/ (git-ignored)
2. holds back the --count newest offers (by date_posted) from the classified COPY
3. serves the page + API on http://127.0.0.1:<port> from the copies (no scraping)
4. after --delay seconds, runs pipeline.sync on the copies: B's model classifies the held-back
   offers again and logs them as arrivals; the page plays them through the desk at its next poll
5. keeps serving until Ctrl-C

The real files under data/raw, data/clean and data/processed are only read, never written.
"""
import argparse
import json
import shutil
import signal
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import pandas as pd  # noqa: E402

import pipeline  # noqa: E402
import serve  # noqa: E402
from pipeline import Paths  # noqa: E402

SOURCE = REPO / "data" / "processed"
DEMO_DIR = REPO / "data" / "live" / "demo"


def prepare(count: int, demo_dir: Path = DEMO_DIR) -> tuple[Paths, pd.DataFrame]:
    """Fresh working copies in demo_dir, with the `count` newest offers removed from the classified copy."""
    demo_dir.mkdir(parents=True, exist_ok=True)
    paths = Paths(demo_dir / "jobs.csv", demo_dir / "jobs_classified.csv", demo_dir / "arrivals.json")
    for p in (paths.jobs_csv, paths.classified_csv, paths.arrivals_json):  # never the team's real files
        assert not p.resolve().is_relative_to(SOURCE.resolve()), f"demo must not write into {SOURCE}"

    shutil.copyfile(SOURCE / "jobs.csv", paths.jobs_csv)
    shutil.copyfile(SOURCE / "jobs_classified.csv", paths.classified_csv)
    paths.arrivals_json.write_text(json.dumps({"seq": 0, "items": []}), encoding="utf-8")

    df = pd.read_csv(paths.classified_csv, dtype=str, keep_default_na=False)
    newest = df.sort_values(["date_posted", "id"], ascending=False).head(max(0, count))
    df.drop(index=newest.index).to_csv(paths.classified_csv, index=False)
    return paths, newest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8001, help="port to serve on (default 8001)")
    ap.add_argument("--delay", type=float, default=45, help="seconds before the offers arrive (default 45)")
    ap.add_argument("--count", type=int, default=3, help="how many newest offers to hold back and replay (default 3)")
    args = ap.parse_args(argv)

    paths, newest = prepare(args.count)
    print(f"[demo] working copies in {paths.jobs_csv.parent}")
    print(f"[demo] held back the {len(newest)} newest offers:")
    for _, r in newest.iterrows():
        print(f"         {r['id']}  {r['date_posted']}  {r['title'][:60]}  ({r['category']})")

    httpd, state = serve.make_server(args.port, paths, refresh=False)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print(f"[demo] serving http://127.0.0.1:{args.port}  ({len(state.jobs)} offers); "
          f"they arrive in {args.delay:g} s", flush=True)

    def later():
        time.sleep(args.delay)
        print("[demo] running pipeline.sync on the copies (loading the model)...", flush=True)
        t0 = time.time()
        try:
            res = pipeline.sync(paths.jobs_csv, paths.classified_csv, paths.arrivals_json)
        except Exception as e:
            print(f"[demo] sync FAILED: {e}", flush=True)
            return
        state.reload()
        log = json.loads(paths.arrivals_json.read_text(encoding="utf-8"))
        print(f"[demo] sync done in {time.time() - t0:.1f} s: {res}; arrivals seq={log['seq']}", flush=True)
        for it in log["items"]:
            top = max(it["probs"], key=it["probs"].get)
            print(f"         seq {it['seq']}: {it['id']} -> {top} {it['probs'][top]:.2f}", flush=True)
        print("[demo] the page picks them up at its next poll (<= 20 s). Ctrl-C to stop.", flush=True)

    threading.Thread(target=later, daemon=True).start()

    def on_term(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, on_term)  # `kill <pid>` stops it cleanly too
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        httpd.shutdown()
        httpd.server_close()
        print("[demo] stopped", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
