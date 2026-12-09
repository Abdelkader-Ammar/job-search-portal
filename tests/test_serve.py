import json
import threading
import urllib.error
import urllib.request

import pandas as pd
import pytest

import pipeline
import serve

COLUMNS = ["id", "title", "company", "location", "sector", "contract_type", "salary",
           "date_posted", "description", "url", "source", "scraped_at",
           "category", "confidence", "low_confidence"]


def _row(job_id, confidence="0.8"):
    return {
        "id": job_id, "title": f"Offre {job_id}", "company": "ACME", "location": "Tunis",
        "sector": "", "contract_type": "CDI", "salary": "", "date_posted": "2026-12-08",
        "description": "é" * 500, "url": f"https://example.com/{job_id}",
        "source": "keejob", "scraped_at": "2026-12-08T10:00:00",
        "category": "Data & IA", "confidence": confidence, "low_confidence": "False",
    }


def _write_classified(path, rows):
    pd.DataFrame(rows, columns=COLUMNS).to_csv(path, index=False)


def _write_arrivals(path, ids):
    path.parent.mkdir(parents=True, exist_ok=True)
    items = [{"seq": n, "id": job_id, "arrived_at": "2026-12-09T10:00:00",
              "probs": {"Data & IA": 0.9, "Autre": 0.1}}
             for n, job_id in enumerate(ids, start=1)]
    path.write_text(json.dumps({"seq": len(ids), "items": items}), encoding="utf-8")


@pytest.fixture
def paths(tmp_path):
    p = pipeline.Paths(
        jobs_csv=tmp_path / "jobs.csv",
        classified_csv=tmp_path / "jobs_classified.csv",
        arrivals_json=tmp_path / "live" / "arrivals.json",
    )
    _write_classified(p.classified_csv, [_row("a"), _row("b", confidence=""), _row("c")])
    _write_arrivals(p.arrivals_json, ["b", "gone", "c"])
    return p


@pytest.fixture
def server(paths):
    httpd, state = serve.make_server(0, paths=paths, refresh=False)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    yield base, state
    httpd.shutdown()
    httpd.server_close()


def _get(url):
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.status, resp.headers, resp.read()


def _get_json(url):
    status, headers, body = _get(url)
    return status, headers, json.loads(body.decode("utf-8"))


def test_job_record_fields():
    rec = serve.job_record(_row("a", confidence=""))
    assert rec["i"] == "a"
    assert rec["f"] == 0.0
    assert rec["p"] == ""
    assert len(rec["x"]) == 420
    assert len(rec["D"]) == 500
    assert serve.job_record(_row("a", confidence="0.8"))["f"] == pytest.approx(0.8)


def test_jobs_endpoint(server):
    base, _ = server
    status, headers, data = _get_json(base + "/api/jobs")
    assert status == 200
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    assert headers["Cache-Control"] == "no-store"
    assert len(data["jobs"]) == 3
    assert {"i", "t", "g", "f", "D"} <= set(data["jobs"][0])
    assert data["jobs"][0]["g"] == "Data & IA"
    assert isinstance(data["updated"], str)


def test_arrivals_after_out_of_range(server):
    base, _ = server
    status, _, data = _get_json(base + "/api/arrivals?after=999")
    assert status == 200
    assert data["items"] == []
    assert data["seq"] == 3

    status, _, data = _get_json(base + "/api/arrivals?after=-5")
    assert status == 200
    # "gone" is no longer in the jobs, so it is skipped
    assert [it["i"] for it in data["items"]] == ["b", "c"]
    first = data["items"][0]
    assert first["seq"] == 1
    assert first["probs"] == {"Data & IA": 0.9, "Autre": 0.1}
    assert first["arrived_at"] == "2026-12-09T10:00:00"


def test_arrivals_after_n_and_invalid(server):
    base, _ = server
    _, _, data = _get_json(base + "/api/arrivals?after=2")
    assert [it["seq"] for it in data["items"]] == [3]
    _, _, data = _get_json(base + "/api/arrivals?after=abc")
    assert [it["seq"] for it in data["items"]] == [1, 3]
    _, _, data = _get_json(base + "/api/arrivals")
    assert [it["seq"] for it in data["items"]] == [1, 3]


def test_status_no_refresh(server):
    base, _ = server
    status, _, data = _get_json(base + "/api/status")
    assert status == 200
    assert data["running"] is False
    assert data["next_at"] is None
    assert data["last"] is None
    assert data["interval_min"] == 45
    assert data["seq"] == 3
    assert data["total"] == 3
    assert isinstance(data["model"], str) and data["model"]


def test_jobs_snapshot_swapped_after_sync(server, paths):
    base, state = server
    _write_classified(paths.classified_csv, [_row("a"), _row("b"), _row("c"), _row("d")])
    _, _, data = _get_json(base + "/api/jobs")
    assert len(data["jobs"]) == 3  # snapshot unchanged until reload
    state.reload()
    _, _, data = _get_json(base + "/api/jobs")
    assert len(data["jobs"]) == 4
    assert data["jobs"][-1]["i"] == "d"


def test_static_and_unknown(server):
    base, _ = server
    status, headers, body = _get(base + "/")
    assert status == 200
    assert "text/html" in headers["Content-Type"]
    assert b"<html" in body.lower()
    with pytest.raises(urllib.error.HTTPError) as err:
        _get(base + "/nope/missing.txt")
    assert err.value.code == 404
    with pytest.raises(urllib.error.HTTPError) as err:
        _get(base + "/api/unknown")
    assert err.value.code == 404


def test_model_name_fallback(tmp_path):
    assert serve.model_name(tmp_path / "missing.json") == "unknown"
    f = tmp_path / "winner.json"
    f.write_text(json.dumps({"type": "e5_logreg", "model_name": "E5 + LogReg"}))
    assert serve.model_name(f) == "E5 + LogReg"
    f.write_text("not json")
    assert serve.model_name(f) == "unknown"


def test_refresh_loop_survives_failure(paths, monkeypatch):
    calls = []

    def fake_run_once(refresh, paths):
        calls.append(refresh)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return {"ok": True, "new_by_site": {}, "added": 0, "removed": 0, "total": 3,
                "error": None, "finished_at": "2026-12-09T10:00:00"}

    monkeypatch.setattr(serve.pipeline, "run_once", fake_run_once)
    state = serve.State(paths, refresh=True, interval_min=45)
    state.run_refresh()  # first run raises inside; must not propagate
    assert state.status["running"] is False
    assert state.status["last"]["ok"] is False
    state.run_refresh()
    assert state.status["last"]["ok"] is True
    assert calls == [True, True]


@pytest.mark.parametrize("value", ["0", "-5"])
def test_interval_must_be_positive(value, capsys, monkeypatch):
    def no_server(*a, **k):
        raise AssertionError("must fail at argument parsing, before any server starts")

    monkeypatch.setattr(serve, "make_server", no_server)
    with pytest.raises(SystemExit) as exc:
        serve.main(["--interval", value, "--no-refresh"])
    assert exc.value.code == 2
    assert "--interval" in capsys.readouterr().err
