"""fetch with stub downloaders: no network."""
import json
from datetime import datetime

import pytest
from conftest import write_sources, write_status

from pipeline import acquire, manifest
from pipeline.acquire import SGT

WHEN = datetime(2026, 11, 5, 9, 7, 30, tzinfo=SGT)


def clock(*times):
    it = iter(times or [WHEN] * 20)
    return lambda: next(it)


def stub(**payloads):
    """Downloaders returning fixed payloads per kind, recording each URL called."""
    calls = []

    def make(kind):
        def download(url, **kw):
            calls.append((kind, url, kw) if kw else (kind, url))
            return payloads[kind], ""
        return download
    return {k: make(k) for k in payloads}, calls


def release(repo, rows, rid="2026-11"):
    write_sources(repo / "config/releases" / rid / "sources.csv", rows)
    return repo / "data/raw/hdb" / rid


# ---------------------------------------------------------------- naming

def test_snapshot_filename():
    assert acquire.snapshot_filename("rates", WHEN, "html") == "rates_2026-11-05T0907.html"


@pytest.mark.parametrize("filename, expected", [
    ("site_plan_plantation_dew_2026-11-05.png", ("site_plan_plantation_dew", "2026-11-05")),
    ("rates_2026-11-05T0907.html", ("rates", "2026-11-05T09:07")),
    ("planning_area_boundary_2019_nosea_2026-11-05.geojson",
     ("planning_area_boundary_2019_nosea", "2026-11-05")),
    ("annex_a.pdf", None),
    ("annex_a_2026-13-01.pdf", None),
    ("annex_a_2026-11-05T2460.pdf", None),
    ("annex_a_2026-11-05", None),
    ("Annex_A_2026-11-05.pdf", None),
])
def test_parse_snapshot_filename(filename, expected):
    assert acquire.parse_snapshot_filename(filename) == expected


def test_parse_round_trips():
    name = acquire.snapshot_filename("annex_b", WHEN, "pdf")
    assert acquire.parse_snapshot_filename(name) == ("annex_b", "2026-11-05T09:07")


# ---------------------------------------------------------------- skip and repeat

def test_first_fetch_downloads_and_records(repo):
    raw = release(repo, [{"name": "annex_a", "stage": "launch", "url": "https://h/a.pdf",
                          "kind": "pdf", "repeat": "no"}])
    downloaders, calls = stub(pdf=[("pdf", b"%PDF-1")])
    report = acquire.fetch(repo, "2026-11", downloaders, clock())
    assert not report.failed and calls == [("pdf", "https://h/a.pdf")]
    assert (raw / "launch/annex_a_2026-11-05T0907.pdf").read_bytes() == b"%PDF-1"
    [row] = manifest.read(repo)
    assert row["path"] == "data/raw/hdb/2026-11/launch/annex_a_2026-11-05T0907.pdf"
    assert (row["release"], row["source_name"], row["source_url"]) == (
        "2026-11", "annex_a", "https://h/a.pdf")
    assert (row["retrieved_at"], row["retrieved_at_basis"]) == (
        "2026-11-05T09:07:30+08:00", "fetch")
    assert row["sha256"] == manifest.sha256_bytes(b"%PDF-1") and row["bytes"] == "6"


def test_repeat_no_skips_when_manifest_has_snapshot(repo):
    """Recognised through the manifest's source_name, whatever the file is called."""
    raw = release(repo, [{"name": "annex_a", "stage": "launch", "url": "https://h/a.pdf",
                          "kind": "pdf", "repeat": "no"}])
    (raw / "launch").mkdir(parents=True)
    (raw / "launch/Annex-A.pdf").write_bytes(b"old")
    manifest.append(repo, [{**dict.fromkeys(manifest.FIELDS, ""),
                            "path": "data/raw/hdb/2026-11/launch/Annex-A.pdf",
                            "sha256": manifest.sha256_bytes(b"old"), "bytes": "3",
                            "source_name": "annex_a", "retrieved_at": "2026-11-04"}])
    downloaders, calls = stub(pdf=[("pdf", b"%PDF-new")])
    report = acquire.fetch(repo, "2026-11", downloaders, clock())
    assert calls == [] and "skipped" in report.rows[0][1]
    assert len(manifest.read(repo)) == 1


def test_snapshot_of_same_name_in_other_release_does_not_count(repo):
    release(repo, [{"name": "press_release", "stage": "launch", "url": "https://h/p",
                    "kind": "html", "repeat": "no"}])
    other = repo / "data/raw/hdb/2026-06/launch"
    other.mkdir(parents=True)
    (other / "press_release.html").write_bytes(b"june")
    manifest.append(repo, [{**dict.fromkeys(manifest.FIELDS, ""),
                            "path": "data/raw/hdb/2026-06/launch/press_release.html",
                            "sha256": manifest.sha256_bytes(b"june"), "bytes": "4",
                            "source_name": "press_release", "retrieved_at": "2026-10-28"}])
    downloaders, calls = stub(html=[("html", b"<html>nov")])
    acquire.fetch(repo, "2026-11", downloaders, clock())
    assert len(calls) == 1


def test_repeat_yes_keeps_only_changed_content(repo):
    raw = release(repo, [{"name": "rates", "stage": "rates", "url": "https://h/r",
                          "kind": "js_page", "repeat": "yes"}])
    t1 = WHEN
    t2 = WHEN.replace(hour=10)
    t3 = WHEN.replace(hour=11)
    # 1st: kept (html + pdf)
    acquire.fetch(repo, "2026-11", stub(js_page=[("html", b"A"), ("pdf", b"P1")])[0],
                  clock(t1, t1))
    # 2nd: same HTML, different PDF render: not kept
    report = acquire.fetch(repo, "2026-11",
                           stub(js_page=[("html", b"A"), ("pdf", b"P2")])[0], clock(t2, t2))
    assert "unchanged, not kept" in report.rows[0][1]
    # 3rd: HTML changed: kept
    acquire.fetch(repo, "2026-11", stub(js_page=[("html", b"B"), ("pdf", b"P3")])[0],
                  clock(t3, t3))
    names = sorted(p.name for p in (raw / "rates").iterdir())
    assert names == ["rates_2026-11-05T0907.html", "rates_2026-11-05T0907.pdf",
                     "rates_2026-11-05T1107.html", "rates_2026-11-05T1107.pdf"]
    rows = manifest.read(repo)
    assert len(rows) == 4 and all(r["source_name"] == "rates" for r in rows)


def _state(repo, *states, rid="2026-02"):
    write_status(repo / "config/releases" / rid / "status.csv",
                 [(s, d, "press_release", "") for s, d in states])


RATES = {"name": "rates", "stage": "rates", "url": "https://h/r", "kind": "js_page",
         "repeat": "yes"}
PREVIEW = {"name": "preview", "stage": "preview", "url": "", "kind": "manual", "repeat": "no"}


def test_closed_release_skips_repeat_yes_rows(repo):
    raw = release(repo, [RATES], rid="2026-02")
    _state(repo, ("launched", "2026-02-11"), ("closed", "2026-02-18"))
    downloaders, calls = stub(js_page=[("html", b"A"), ("pdf", b"P")])
    report = acquire.fetch(repo, "2026-02", downloaders, clock())
    assert calls == [] and report.rows == [("rates", "closed, not re-fetched")]
    assert not report.failed and not (raw / "rates").exists()
    # --refetch still downloads
    report = acquire.fetch(repo, "2026-02", downloaders, clock(), refetch="rates")
    assert len(calls) == 1 and report.rows[0][1].startswith("downloaded")


def test_launched_release_still_fetches_repeat_yes_rows(repo):
    release(repo, [RATES], rid="2026-02")
    _state(repo, ("launched", "2026-02-11"))
    downloaders, calls = stub(js_page=[("html", b"A"), ("pdf", b"P")])
    acquire.fetch(repo, "2026-02", downloaders, clock())
    assert len(calls) == 1


def test_missing_manual_row_past_its_stage_is_information(repo):
    release(repo, [PREVIEW, {**PREVIEW, "name": "site_plan_x", "stage": "launch"}], rid="2026-02")
    _state(repo, ("preview", "2026-01-20"), ("launched", "2026-02-11"))
    report = acquire.fetch(repo, "2026-02", {}, clock())
    assert dict(report.rows) == {
        "preview": "manual: none saved; info: launched release is past the preview stage",
        "site_plan_x": "manual: none saved yet"}
    assert not report.failed
    from pipeline import cli
    assert cli.cmd_fetch(type("A", (), {"target": "2026-02", "refetch": None, "reason": ""})(),
                         repo) == 0


def test_passed_stages_follow_the_state():
    s = {"states": ["preview", "launched", "closed"], "stages": ["preview", "launch", "rates"]}
    assert acquire.passed_stages(s, "preview") == set()
    assert acquire.passed_stages(s, "launched") == {"preview"}
    assert acquire.passed_stages(s, "closed") == {"preview", "launch"}
    assert acquire.passed_stages(s, None) == set()


def test_repeat_yes_compares_against_latest_not_any(repo):
    """A -> B -> A: the third fetch differs from the latest (B), so it is kept."""
    raw = release(repo, [{"name": "rates", "stage": "rates", "url": "https://h/r",
                          "kind": "html", "repeat": "yes"}])
    for hour, body in [(9, b"A"), (10, b"B"), (11, b"A")]:
        acquire.fetch(repo, "2026-11", stub(html=[("html", body)])[0],
                      clock(*[WHEN.replace(hour=hour)] * 2))
    assert len(list((raw / "rates").iterdir())) == 3


def test_never_overwrites_existing_file(repo):
    raw = release(repo, [{"name": "rates", "stage": "rates", "url": "https://h/r",
                          "kind": "html", "repeat": "yes"}])
    acquire.fetch(repo, "2026-11", stub(html=[("html", b"A")])[0], clock())
    report = acquire.fetch(repo, "2026-11", stub(html=[("html", b"B")])[0], clock())
    assert report.failed and "already exists" in report.rows[0][1]
    assert (raw / "rates/rates_2026-11-05T0907.html").read_bytes() == b"A"
    assert len(manifest.read(repo)) == 1


def test_blank_url_failed_row_and_others_continue(repo):
    release(repo, [
        {"name": "press_release", "stage": "launch", "url": "", "kind": "html", "repeat": "no"},
        {"name": "annex_a", "stage": "launch", "url": "https://h/a", "kind": "pdf",
         "repeat": "no"},
        {"name": "annex_b", "stage": "launch", "url": "https://h/b", "kind": "html",
         "repeat": "no"},
    ])

    def broken(url):
        raise acquire.FetchError("HTTP 403")
    report = acquire.fetch(repo, "2026-11",
                           {"pdf": broken, "html": lambda u: ([("html", b"<html>")], "")}, clock())
    msgs = dict(report.rows)
    assert msgs["press_release"] == "no URL yet"
    assert msgs["annex_a"] == "FAILED: HTTP 403"
    assert msgs["annex_b"].startswith("downloaded:")
    assert report.failed


# ---------------------------------------------------------------- manual saves

def test_manual_saves_registered_and_strays_listed(repo):
    raw = release(repo, [
        {"name": "site_plan_plantation_dew", "stage": "launch", "kind": "manual",
         "repeat": "no", "url": "https://homes.hdb.gov.sg/x"},
        {"name": "site_plan_bayshore_oasis", "stage": "launch", "kind": "manual",
         "repeat": "no"},
        {"name": "annex_a", "stage": "launch", "url": "https://h/a", "kind": "pdf",
         "repeat": "no"},
    ])
    (raw / "launch").mkdir(parents=True)
    (raw / "rates").mkdir()
    (raw / "launch/site_plan_plantation_dew_2026-11-05.png").write_bytes(b"png")
    (raw / "launch/annex_a_2026-11-04T1530.pdf").write_bytes(b"%PDF")   # blocked site
    (raw / "launch/notes.txt").write_bytes(b"x")                        # bad name
    (raw / "launch/site_plan_unknown_2026-11-05.png").write_bytes(b"x") # no such source
    (raw / "rates/annex_a_2026-11-05.pdf").write_bytes(b"x")            # wrong folder
    downloaders, calls = stub(pdf=[("pdf", b"%PDF-new")])
    report = acquire.fetch(repo, "2026-11", downloaders, clock())

    assert calls == []  # the hand-saved annex counts as its snapshot
    msgs = dict(report.rows)
    assert msgs["site_plan_plantation_dew"] == "manual: 1 registered"
    assert msgs["site_plan_bayshore_oasis"] == "manual: none saved yet"
    assert msgs["annex_a"].startswith("skipped")
    assert not report.failed

    rows = {r["source_name"]: r for r in manifest.read(repo)}
    assert set(rows) == {"site_plan_plantation_dew", "annex_a"}
    plan = rows["site_plan_plantation_dew"]
    assert (plan["retrieved_at"], plan["retrieved_at_basis"], plan["source_url"]) == (
        "2026-11-05", "manual", "https://homes.hdb.gov.sg/x")
    assert rows["annex_a"]["retrieved_at"] == "2026-11-04T15:30"
    unregistered = dict(report.unregistered)
    assert set(unregistered) == {"data/raw/hdb/2026-11/launch/notes.txt",
                                 "data/raw/hdb/2026-11/launch/site_plan_unknown_2026-11-05.png",
                                 "data/raw/hdb/2026-11/rates/annex_a_2026-11-05.pdf"}

    # Second run: nothing new to register, still reported as registered.
    report = acquire.fetch(repo, "2026-11", downloaders, clock())
    assert report.registered == [] and len(manifest.read(repo)) == 2
    assert dict(report.rows)["site_plan_plantation_dew"] == "manual: 1 registered"


def test_policy_and_dataset_snapshots_go_to_their_folders(repo):
    write_sources(repo / "config/policy_sources.csv",
                  [{"name": "grants", "stage": "policy", "url": "https://h/g", "kind": "html",
                    "repeat": "no"}])
    write_sources(repo / "config/dataset_sources.csv",
                  [{"name": "resale_prices", "stage": "dataset", "kind": "datagovsg",
                    "url": "https://data.gov.sg/datasets?resultId=d_8b84", "repeat": "no"}])
    acquire.fetch(repo, "policy", stub(html=[("html", b"<html>")])[0], clock())
    acquire.fetch(repo, "datasets", stub(datagovsg=[("csv", b"a,b")])[0], clock())
    paths = [r["path"] for r in manifest.read(repo)]
    assert paths == ["data/raw/hdb/policy/grants_2026-11-05T0907.html",
                     "data/raw/datagovsg/resale_prices_2026-11-05T0907.csv"]
    assert [r["publisher"] for r in manifest.read(repo)] == ["HDB", "data.gov.sg"]


def write_reference(repo, rows):
    from pipeline.sources import REFERENCE_COLUMNS, write_csv
    write_csv(repo / "config/reference_sources.csv", REFERENCE_COLUMNS,
              [{**dict.fromkeys(REFERENCE_COLUMNS, ""), **r} for r in rows])


def test_reference_snapshots_go_to_their_publishers_folder(repo):
    write_reference(repo, [
        {"name": "osm_copyright", "stage": "reference", "url": "https://h/c", "kind": "html",
         "repeat": "no", "publisher": "OpenStreetMap Foundation"},
        {"name": "lta_guide", "stage": "reference", "url": "https://h/l", "kind": "pdf",
         "repeat": "no", "publisher": "Land Transport Authority (LTA)"}])
    downloaders = stub(html=[("html", b"<html>")], pdf=[("pdf", b"%PDF")])[0]
    acquire.fetch(repo, "reference", downloaders, clock())
    rows = manifest.read(repo)
    assert [(r["path"], r["publisher"]) for r in rows] == [
        ("data/raw/reference/openstreetmap_foundation/osm_copyright_2026-11-05T0907.html",
         "OpenStreetMap Foundation"),
        ("data/raw/reference/land_transport_authority_lta/lta_guide_2026-11-05T0907.pdf",
         "Land Transport Authority (LTA)")]


def test_reference_manual_save_must_sit_in_its_publishers_folder(repo):
    write_reference(repo, [{"name": "terms", "stage": "reference", "kind": "manual",
                            "repeat": "no", "publisher": "Some Org"}])
    right = repo / "data/raw/reference/some_org/terms_2026-11-05.html"
    wrong = repo / "data/raw/reference/other/terms_2026-11-06.html"
    for p in (right, wrong):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"<html>")
    report = acquire.fetch(repo, "reference", stub()[0], clock())
    assert [r["path"] for r in report.registered] == [
        "data/raw/reference/some_org/terms_2026-11-05.html"]
    assert report.registered[0]["publisher"] == "Some Org"
    assert report.unregistered == [("data/raw/reference/other/terms_2026-11-06.html",
                                    "'terms' snapshots belong in data/raw/reference/some_org/")]


# ---------------------------------------------------------------- data.gov.sg polling

def test_polling_comes_from_settings_per_dataset(repo):
    """The real settings.yaml: resale_prices gets 30 polls x 12 s; others the default."""
    settings = acquire.load_settings(repo)
    assert acquire.datagovsg_polling(settings, "resale_prices") == {"polls": 30, "wait": 12}
    assert acquire.datagovsg_polling(settings, "mrt_station_exits") == {"polls": 5, "wait": 12}


def test_fetch_passes_the_datasets_polling_to_the_downloader(repo):
    write_sources(repo / "config/dataset_sources.csv",
                  [{"name": "resale_prices", "stage": "dataset", "kind": "datagovsg",
                    "url": "https://data.gov.sg/datasets?resultId=d_8b84", "repeat": "no"}])
    downloaders, calls = stub(datagovsg=[("csv", b"a,b")])
    acquire.fetch(repo, "datasets", downloaders, clock())
    assert calls == [("datagovsg", "https://data.gov.sg/datasets?resultId=d_8b84",
                      {"polls": 30, "wait": 12})]


@pytest.mark.parametrize("entry, match", [({"polls": 30, "wait_s": 5}, "under 12 s"),
                                          ({"polls": 0, "wait_s": 12}, "positive integer")])
def test_polling_below_12_s_or_without_polls_is_refused(entry, match):
    with pytest.raises(acquire.FetchError, match=match):
        acquire.datagovsg_polling({"datagovsg_polling": {"resale_prices": entry}}, "resale_prices")


class FakeSession:
    """initiate-download, then `ready_after` poll-downloads before the signed URL, then the
    file. Records every URL."""
    def __init__(self, ready_after):
        self.ready_after, self.polls, self.urls = ready_after, 0, []

    def get(self, url, timeout=None):
        self.urls.append(url)
        class R:
            status_code = 201
            content = b"month,town\n"
            def json(self_inner):
                return self_inner.body
        r = R()
        if "poll-download" in url:
            self.polls += 1
            r.body = {"code": 0, "data": ({"url": "https://s3.example/f.csv?sig=1",
                                           "status": "DOWNLOAD_SUCCESS"}
                                          if self.polls >= self.ready_after else {})}
        else:
            r.body = {"code": 0, "data": {}}
            r.status_code = 200 if url.startswith("https://s3") else 201
        return r


def test_download_polls_up_to_the_configured_count_12_s_apart():
    s, sleeps = FakeSession(ready_after=8), []
    files, _ = acquire.download_datagovsg("https://data.gov.sg/datasets?resultId=d_8b84",
                                          polls=30, wait=12, session=s, sleep=sleeps.append)
    assert files == [("csv", b"month,town\n")]
    assert s.polls == 8 and sleeps == [12] * 8          # one 12 s wait before every poll


def test_download_gives_up_after_the_configured_count():
    s, sleeps = FakeSession(ready_after=99), []
    with pytest.raises(acquire.FetchError, match="not ready after 5 polls \\(60 s\\)"):
        acquire.download_datagovsg("https://data.gov.sg/datasets?resultId=d_8b84",
                                   polls=5, wait=12, session=s, sleep=sleeps.append)
    assert sleeps == [12] * 5


META_URL = "https://api-production.data.gov.sg/v2/public/api/datasets/d_8b84/metadata"


class MetaSession:
    def __init__(self, body):
        self.body, self.urls = body, []

    def get(self, url, timeout=None):
        self.urls.append(url)
        body, raw = self.body, json.dumps(self.body).encode()
        class R:
            status_code = 200
            content = raw
            def json(self_inner):
                return body
        return R()


def test_metadata_download_is_one_get_after_a_12_s_wait():
    s, sleeps = MetaSession({"code": 0, "data": {"name": "Resale flat prices"}}), []
    files, note = acquire.download_datagovsg_metadata(META_URL, session=s, sleep=sleeps.append)
    assert s.urls == [META_URL] and sleeps == [12] and note == ""
    assert files == [("json", json.dumps(s.body).encode())]       # saved as answered


@pytest.mark.parametrize("url, body, match", [
    ("https://data.gov.sg/datasets?resultId=d_8b84", {"code": 0, "data": {"name": "x"}},
     "not a data.gov.sg metadata url"),
    (META_URL, {"code": 0, "data": {"name": " "}}, "no dataset name"),
    (META_URL, {"code": 1, "errorMsg": "nope"}, "nope"),
])
def test_metadata_download_refuses_a_bad_url_or_answer(url, body, match):
    with pytest.raises(acquire.FetchError, match=match):
        acquire.download_datagovsg_metadata(url, session=MetaSession(body), sleep=lambda s: None)


# ---------------------------------------------------------------- manifest integrity

def put_snapshot(repo, rel, data):
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    manifest.append(repo, [{**dict.fromkeys(manifest.FIELDS, ""), "path": rel,
                            "sha256": manifest.sha256_bytes(data), "bytes": len(data),
                            "source_name": "x"}])


@pytest.mark.parametrize("damage", ["edit", "delete"])
def test_manifest_mismatch_stops_and_writes_nothing(repo, damage):
    raw = release(repo, [
        {"name": "annex_a", "stage": "launch", "url": "https://h/a", "kind": "pdf",
         "repeat": "no"},
        {"name": "site_plan_x", "stage": "launch", "kind": "manual", "repeat": "no"},
    ])
    put_snapshot(repo, "data/raw/datagovsg/old.csv", b"original")
    target = repo / "data/raw/datagovsg/old.csv"
    if damage == "edit":
        target.write_bytes(b"edited")
    else:
        target.unlink()
    (raw / "launch").mkdir(parents=True)
    (raw / "launch/site_plan_x_2026-11-05.png").write_bytes(b"png")
    before = (repo / "data/manifest.csv").read_bytes()
    downloaders, calls = stub(pdf=[("pdf", b"%PDF")])

    with pytest.raises(manifest.ManifestError, match="old.csv"):
        acquire.fetch(repo, "2026-11", downloaders, clock())
    assert calls == []
    assert (repo / "data/manifest.csv").read_bytes() == before
    assert sorted(p.name for p in (raw / "launch").iterdir()) == ["site_plan_x_2026-11-05.png"]


def test_manifest_wrong_columns_stops(repo):
    (repo / "data/manifest.csv").write_text("path,sha256,bytes,exercise\n", encoding="utf-8")
    release(repo, [])
    with pytest.raises(manifest.ManifestError, match="columns"):
        acquire.fetch(repo, "2026-11", {}, clock())


def test_invalid_sources_stop_fetch(repo):
    release(repo, [{"name": "Bad Name", "stage": "launch", "kind": "pdf", "repeat": "no"}])
    with pytest.raises(ValueError, match="snake_case"):
        acquire.fetch(repo, "2026-11", {}, clock())


def test_downloader_note_goes_into_manifest_rows(repo):
    release(repo, [{"name": "rates", "stage": "rates", "url": "https://h/r",
                    "kind": "js_page", "repeat": "yes"}])
    downloaders = {"js_page": lambda u: ([("html", b"A"), ("pdf", b"P")], acquire.IDLE_NOTE)}
    acquire.fetch(repo, "2026-11", downloaders, clock())
    html, pdf = manifest.read(repo)
    assert html["notes"] == "network idle not reached after 15 s"
    assert pdf["notes"] == ("PDF print rendered by Playwright, visual record only; "
                            "network idle not reached after 15 s")


# ---------------------------------------------------------------- --refetch

def test_refetch_downloads_one_row_despite_repeat_no(repo):
    raw = release(repo, [
        {"name": "modes_of_sale", "stage": "launch", "url": "https://h/m", "kind": "js_page",
         "repeat": "no"},
        {"name": "annex_a", "stage": "launch", "url": "https://h/a", "kind": "pdf",
         "repeat": "no"},
    ])
    acquire.fetch(repo, "2026-11", {"js_page": lambda u: ([("html", b"shell"), ("pdf", b"P")], ""),
                                    "pdf": lambda u: ([("pdf", b"%PDF")], "")}, clock())
    downloaders, calls = stub(js_page=[("html", b"full"), ("pdf", b"P2")], pdf=[("pdf", b"x")])
    later = WHEN.replace(hour=10)
    report = acquire.fetch(repo, "2026-11", downloaders, clock(later, later),
                           refetch="modes_of_sale", reason="html capture was an empty shell")
    assert calls == [("js_page", "https://h/m")]          # annex_a not touched
    assert [n for n, _ in report.rows] == ["modes_of_sale"]
    names = sorted(p.name for p in (raw / "launch").iterdir())
    assert "modes_of_sale_2026-11-05T0907.html" in names      # earlier snapshot kept
    assert "modes_of_sale_2026-11-05T1007.html" in names
    new = [r for r in manifest.read(repo) if "T1007" in r["path"]]
    assert [r["notes"] for r in new] == [
        "refetch: html capture was an empty shell",
        "PDF print rendered by Playwright, visual record only; "
        "refetch: html capture was an empty shell"]


def test_refetch_keeps_even_unchanged_content_and_notes_without_reason(repo):
    raw = release(repo, [{"name": "rates", "stage": "rates", "url": "https://h/r",
                          "kind": "html", "repeat": "yes"}])
    acquire.fetch(repo, "2026-11", stub(html=[("html", b"A")])[0], clock())
    later = WHEN.replace(hour=10)
    acquire.fetch(repo, "2026-11", stub(html=[("html", b"A")])[0], clock(later, later),
                  refetch="rates")
    assert len(list((raw / "rates").iterdir())) == 2
    assert manifest.read(repo)[-1]["notes"] == "refetch"


@pytest.mark.parametrize("name, message", [
    ("annex_z", "no such row"),
    ("site_plan_x", "manual"),
    ("press_release", "no URL"),
])
def test_refetch_rejects_unusable_rows_before_writing(repo, name, message):
    release(repo, [
        {"name": "site_plan_x", "stage": "launch", "kind": "manual", "repeat": "no"},
        {"name": "press_release", "stage": "launch", "url": "", "kind": "html", "repeat": "no"},
    ])
    before = (repo / "data/manifest.csv").read_bytes()
    with pytest.raises(ValueError, match=message):
        acquire.fetch(repo, "2026-11", {}, clock(), refetch=name)
    assert (repo / "data/manifest.csv").read_bytes() == before


def test_cli_reason_needs_refetch(repo):
    from pipeline import cli
    with pytest.raises(SystemExit):
        cli.main(["fetch", "2026-11", "--reason", "x"], root=repo)


def test_openstreetmap_org_is_sent_the_pipelines_own_name():
    # openstreetmap.org answers a browser User-Agent from a script with HTTP 429 (2026-11-18)
    ua = lambda url: acquire.http_session(url).headers["User-Agent"]
    assert ua("https://www.openstreetmap.org/copyright") == acquire.OWN_USER_AGENT
    assert ua("https://www.hdb.gov.sg/x.html") == acquire.USER_AGENT
    assert ua("") == acquire.USER_AGENT
