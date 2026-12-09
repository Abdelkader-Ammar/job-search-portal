import json

import pandas as pd
import pytest

import pipeline

COLUMNS = ["id", "title", "company", "location", "sector", "contract_type", "salary",
           "date_posted", "description", "url", "source", "scraped_at"]


def _row(job_id):
    return {
        "id": job_id, "title": f"Offre {job_id}", "company": "ACME", "location": "Tunis",
        "sector": "", "contract_type": "CDI", "salary": "", "date_posted": "2026-12-08",
        "description": f"Description de l'offre {job_id}", "url": f"https://example.com/{job_id}",
        "source": "keejob", "scraped_at": "2026-12-08T10:00:00",
    }


def _write_jobs(path, ids):
    pd.DataFrame([_row(i) for i in ids], columns=COLUMNS).to_csv(path, index=False)


def _write_classified(path, ids, category="Autre"):
    df = pd.DataFrame([_row(i) for i in ids], columns=COLUMNS)
    df["category"] = category
    df["confidence"] = "0.8"
    df["low_confidence"] = "False"
    df.to_csv(path, index=False)


def fake_classify(df):
    probs = {c: 0.0125 for c in pipeline.CATEGORIES}
    probs["Autre"] = 0.9
    return pd.DataFrame({
        "category": ["Autre"] * len(df),
        "confidence": [0.9] * len(df),
        "low_confidence": [False] * len(df),
        "probs": [dict(probs) for _ in range(len(df))],
    }, index=df.index)


@pytest.fixture
def paths(tmp_path):
    return pipeline.Paths(
        jobs_csv=tmp_path / "jobs.csv",
        classified_csv=tmp_path / "jobs_classified.csv",
        arrivals_json=tmp_path / "live" / "arrivals.json",
    )


def _read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def test_sync_adds_new_ids(paths):
    _write_jobs(paths.jobs_csv, ["a", "b", "c"])
    _write_classified(paths.classified_csv, ["a", "b"])

    res = pipeline.sync(paths.jobs_csv, paths.classified_csv, paths.arrivals_json,
                        classify_fn=fake_classify)

    assert res == {"added": 1, "removed": 0, "total": 3}
    out = _read(paths.classified_csv)
    assert len(out) == 3
    assert list(out.columns) == COLUMNS + ["category", "confidence", "low_confidence"]
    assert out["id"].tolist() == ["a", "b", "c"]
    assert out.loc[out["id"] == "c", "category"].item() == "Autre"
    arrivals = json.loads(paths.arrivals_json.read_text(encoding="utf-8"))
    assert arrivals["seq"] == 1
    assert [item["id"] for item in arrivals["items"]] == ["c"]
    assert arrivals["items"][0]["seq"] == 1
    assert arrivals["items"][0]["probs"]["Autre"] == 0.9


def test_sync_drops_removed_ids(paths):
    _write_jobs(paths.jobs_csv, ["a", "b"])
    _write_classified(paths.classified_csv, ["a", "b", "c"])
    paths.arrivals_json.parent.mkdir(parents=True)
    paths.arrivals_json.write_text(json.dumps({"seq": 0, "items": []}), encoding="utf-8")
    before = paths.arrivals_json.read_bytes()

    res = pipeline.sync(paths.jobs_csv, paths.classified_csv, paths.arrivals_json,
                        classify_fn=fake_classify)

    assert res == {"added": 0, "removed": 1, "total": 2}
    out = _read(paths.classified_csv)
    assert out["id"].tolist() == ["a", "b"]
    assert paths.arrivals_json.read_bytes() == before


def test_sync_without_classified_file(paths):
    _write_jobs(paths.jobs_csv, ["a", "b"])

    pipeline.sync(paths.jobs_csv, paths.classified_csv, paths.arrivals_json,
                  classify_fn=fake_classify)

    out = _read(paths.classified_csv)
    assert len(out) == 2
    assert out["category"].tolist() == ["Autre", "Autre"]
    arrivals = json.loads(paths.arrivals_json.read_text(encoding="utf-8"))
    assert arrivals["seq"] == 0
    assert arrivals["items"] == []


def test_sync_keeps_existing_categories(paths):
    _write_jobs(paths.jobs_csv, ["a", "b"])
    _write_classified(paths.classified_csv, ["a"], category="Santé")

    def must_not_see_a(df):
        assert "a" not in df["id"].tolist()
        return fake_classify(df)

    pipeline.sync(paths.jobs_csv, paths.classified_csv, paths.arrivals_json,
                  classify_fn=must_not_see_a)

    out = _read(paths.classified_csv)
    assert out.loc[out["id"] == "a", "category"].item() == "Santé"
    assert out.loc[out["id"] == "a", "confidence"].item() == "0.8"
    assert out.loc[out["id"] == "b", "category"].item() == "Autre"


def test_run_once_refresh_error_keeps_data(paths):
    _write_jobs(paths.jobs_csv, ["a", "b", "c"])
    _write_classified(paths.classified_csv, ["a", "b"])
    before = paths.classified_csv.read_bytes()

    def offline():
        raise RuntimeError("offline")

    res = pipeline.run_once(refresh=True, paths=paths, refresh_fn=offline,
                            classify_fn=fake_classify)

    assert res["ok"] is False
    assert res["error"] == "offline"
    assert res["finished_at"]
    assert paths.classified_csv.read_bytes() == before


def test_run_once_no_refresh_syncs(paths):
    _write_jobs(paths.jobs_csv, ["a", "b", "c"])
    _write_classified(paths.classified_csv, ["a", "b"])

    def never_called():
        raise AssertionError("refresh_fn must not run when refresh=False")

    res = pipeline.run_once(refresh=False, paths=paths, refresh_fn=never_called,
                            classify_fn=fake_classify)

    assert res["ok"] is True and res["error"] is None
    assert res["new_by_site"] == {}
    assert (res["added"], res["removed"], res["total"]) == (1, 0, 3)


def test_sync_arrivals_cap_and_seq(paths):
    _write_classified(paths.classified_csv, ["a", "b"])
    _write_jobs(paths.jobs_csv, ["a", "b", "c"])
    pipeline.sync(paths.jobs_csv, paths.classified_csv, paths.arrivals_json,
                  classify_fn=fake_classify)

    new_ids = [f"n{i:03d}" for i in range(250)]
    _write_jobs(paths.jobs_csv, ["a", "b", "c"] + new_ids)
    res = pipeline.sync(paths.jobs_csv, paths.classified_csv, paths.arrivals_json,
                        classify_fn=fake_classify)

    assert res == {"added": 250, "removed": 0, "total": 253}
    arrivals = json.loads(paths.arrivals_json.read_text(encoding="utf-8"))
    assert arrivals["seq"] == 251
    items = arrivals["items"]
    assert len(items) == pipeline.MAX_ARRIVALS == 200
    assert [it["id"] for it in items] == new_ids[-200:]
    assert [it["seq"] for it in items] == list(range(52, 252))


def test_sync_corrupt_arrivals_restarts_log(paths):
    _write_classified(paths.classified_csv, ["a", "b"])
    _write_jobs(paths.jobs_csv, ["a", "b", "c"])
    paths.arrivals_json.parent.mkdir(parents=True)
    paths.arrivals_json.write_text("{not json", encoding="utf-8")

    res = pipeline.sync(paths.jobs_csv, paths.classified_csv, paths.arrivals_json,
                        classify_fn=fake_classify)

    assert res["added"] == 1
    arrivals = json.loads(paths.arrivals_json.read_text(encoding="utf-8"))
    assert arrivals["seq"] == 1
    assert [it["id"] for it in arrivals["items"]] == ["c"]


@pytest.mark.parametrize("exc, message", [
    (SystemExit("merge failed"), "merge failed"),
    (SystemExit(), "SystemExit"),
    (RuntimeError(), "RuntimeError"),
])
def test_run_once_refresh_systemexit_and_empty_errors(paths, exc, message):
    _write_jobs(paths.jobs_csv, ["a", "b", "c"])
    _write_classified(paths.classified_csv, ["a", "b"])
    before = paths.classified_csv.read_bytes()

    def broken():
        raise exc

    res = pipeline.run_once(refresh=True, paths=paths, refresh_fn=broken,
                            classify_fn=fake_classify)

    assert res["ok"] is False
    assert res["error"] == message
    assert res["total"] == 2  # last known classified row count
    assert paths.classified_csv.read_bytes() == before


def test_run_once_reports_failed_sites_as_warnings(paths, capsys):
    _write_jobs(paths.jobs_csv, ["a", "b", "c"])
    _write_classified(paths.classified_csv, ["a", "b"])

    def partly_failing():
        print("[keejob] 1 new")
        print("[farojob] FAILED: HTTP 403")
        return {"keejob": 1, "farojob": 0}

    res = pipeline.run_once(refresh=True, paths=paths, refresh_fn=partly_failing,
                            classify_fn=fake_classify)

    assert res["ok"] is True
    assert res["warnings"] == ["farojob: HTTP 403"]
    assert "[farojob] FAILED: HTTP 403" in capsys.readouterr().out  # still echoed to the log


def test_run_once_warning_trimmed_and_empty_by_default(paths):
    _write_jobs(paths.jobs_csv, ["a"])
    _write_classified(paths.classified_csv, ["a"])

    def long_failure():
        print("[tanitjobs] FAILED: " + "x" * 200)
        return {}

    res = pipeline.run_once(refresh=True, paths=paths, refresh_fn=long_failure,
                            classify_fn=fake_classify)
    assert res["warnings"] == ["tanitjobs: " + "x" * 80]

    res = pipeline.run_once(refresh=False, paths=paths, classify_fn=fake_classify)
    assert res["warnings"] == []


def test_main_loop_waits_minutes(monkeypatch):
    monkeypatch.setattr(pipeline, "run_once", lambda refresh: {
        "ok": True, "new_by_site": {}, "added": 0, "removed": 0, "total": 0,
        "error": None, "finished_at": "now", "warnings": []})
    slept = []

    def fake_sleep(seconds):
        slept.append(seconds)
        raise KeyboardInterrupt

    monkeypatch.setattr(pipeline.time, "sleep", fake_sleep)
    with pytest.raises(KeyboardInterrupt):
        pipeline.main(["--loop", "45", "--no-refresh"])
    assert slept == [45 * 60]
