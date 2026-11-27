"""2026-06 must keep matching the PoC's figures: tests/golden/poc_expected/, written from the
PoC's manual/*.csv, web/data/projects.json and resale_vs_hdb.csv by make_poc_expected.py (the
PoC itself is in a private archive, not in this repository).

Only these differences are allowed, each a deliberate spec change (docs/LEARNINGS.md,
"2026-06 compared with the PoC"):

- flat_variant: the PoC's 'Type 1' / 'Type 2' on 2-room Flexi rows is blank now (Type by
  price match was dropped, user 2026-11-06).
- subsidy_recovery_pct: the PoC's 'none' on Standard projects is blank now; the 'none' is
  subsidy_recovery_status, from the release's mapped classification_rules (block 4c).
- mop_years isn't stored per project any more: it's looked up through classification and
  the mapped classification_rules version (pipeline/policy/lookup.py), and the lookup must
  give the PoC's value for every project (block 4c).
- lat, lon, location_method, walk and resale levels are no longer in these tables (block 5),
  so they aren't compared.

Checked twice: against the committed data/processed/2026-06/ tables, and, when the raw
snapshots are present, against tables freshly extracted from them.
"""
import csv

import pytest
from conftest import REPO

from pipeline import catalogue, run
from pipeline.policy import lookup
from pipeline.tables import launch

R = "2026-06"
POC = REPO / "tests" / "golden" / "poc_expected"
RAW = REPO / "data" / "raw" / "hdb" / R / "launch" / "annex_a.pdf"
FLAT_FIELDS = ["units", "internal_floor_area_sqm", "price_min", "price_max", "est_wait_months"]
PROJECT_FIELDS = ["town", "project_name", "classification"]


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def committed_tables():
    return {t: read(REPO / "data" / "processed" / R / f"{t}.csv") for t in run.LAUNCH_TABLES}


def fresh_tables():
    cat = catalogue.load(REPO)
    extracts, matches, _ = run.extract_all(REPO, R, cat)
    interim, _, checks, _ = run.validate(cat, extracts, matches)
    assert all(c.ok for c in checks), [c for c in checks if not c.ok]
    status = read(REPO / "config" / "releases" / R / "status.csv")
    rates_status, recovery, state_checks, _ = run.release_state(REPO, R, status[-1]["state"],
                                                                status, interim)
    assert all(c.ok for c in state_checks), [c for c in state_checks if not c.ok]
    built = launch.build(R, status, interim, cat.tables, rates_status, recovery)
    return {t: [{k: str(v) for k, v in r.items()} for r in rows] for t, rows in built.items()}


SOURCES = [pytest.param(committed_tables, id="committed"),
           pytest.param(fresh_tables, id="fresh", marks=pytest.mark.skipif(
               not RAW.exists(), reason="raw snapshots not present"))]


@pytest.fixture(scope="module", params=SOURCES)
def tables(request):
    return request.param()


def allowed_variant(poc, new):
    return poc["flat_type"] == "2-room Flexi" and poc["flat_variant"] in ("Type 1", "Type 2") \
        and new["flat_variant"] == ""


def test_projects_match(tables):
    poc = {r["project_id"]: r for r in read(POC / "projects.csv")}
    new = {r["project_id"]: r for r in tables["projects"]}
    assert set(new) == set(poc)
    for pid, a in poc.items():
        b = new[pid]
        assert [b[f] for f in PROJECT_FIELDS] == [a[f] for f in PROJECT_FIELDS], pid
        if a["classification"] == "Standard":
            assert (a["subsidy_recovery_pct"], b["subsidy_recovery_pct"],
                    b["subsidy_recovery_status"]) == ("none", "", "none"), pid
        else:
            assert b["subsidy_recovery_pct"] == a["subsidy_recovery_pct"], pid
            assert b["subsidy_recovery_status"] == "per_project", pid


def test_mop_looked_up_through_classification(tables):
    """The PoC stored mop_years per project; now it's classification -> mapped version."""
    assert "mop_years" not in tables["projects"][0]
    new = {r["project_id"]: r for r in tables["projects"]}
    for a in read(POC / "projects.csv"):
        mop = lookup.mop_years(REPO, R, new[a["project_id"]]["classification"])
        assert mop == int(a["mop_years"]), a["project_id"]


def test_flat_types_match(tables):
    key = lambda r: (r["project_id"], r["flat_type"], r["floor_area_sqm"])
    poc = {key(r): r for r in read(POC / "flat_types.csv")}
    new = {key(r): r for r in tables["flat_types"]}
    assert len(new) == len(tables["flat_types"]) == 28
    assert set(new) == set(poc)
    for k, a in poc.items():
        b = new[k]
        assert [b[f] for f in FLAT_FIELDS] == [a[f] for f in FLAT_FIELDS], k
        assert b["flat_variant"] == a["flat_variant"] or allowed_variant(a, b), k


def test_projects_json_matches(tables):
    """The PoC page's projects.json, as its rows in poc_expected/projects_json_flats.csv."""
    rows = read(POC / "projects_json_flats.csv")
    flats = tables["flat_types"]
    projects = {r["project_id"]: r for r in tables["projects"]}
    assert {r["project_id"] for r in rows} == set(projects)
    for pid in projects:
        mine_rows = [r for r in rows if r["project_id"] == pid]
        b = projects[pid]
        assert all([b[f] for f in PROJECT_FIELDS] == [p[f] for f in PROJECT_FIELDS] for p in mine_rows)
        flat_fields = ("flat_type", "units", "floor_area_sqm", "price_min", "price_max")
        mine = sorted(tuple(r[f] for f in flat_fields) for r in flats if r["project_id"] == pid)
        theirs = sorted(tuple(p[f] for f in flat_fields) for p in mine_rows)
        assert mine == theirs, pid


def test_hdb_comparables_match(tables):
    ids = {r["project_name"]: r["project_id"] for r in tables["projects"]}
    new = {(r["project_id"], r["flat_type"]): r for r in tables["hdb_resale_comparables"]}
    poc = {}
    for r in read(POC / "hdb_comparables.csv"):
        poc[(ids[r["project_name"]], r["flat_type"])] = r
    with_row = {k for k, r in poc.items() if r["has_hdb_row"] == "True"}
    assert set(new) == with_row
    for k in with_row:
        a, b = poc[k], new[k]
        if a["hdb_min"] == "":
            assert b["no_comparables"] == "true", k
        else:
            assert b["no_comparables"] == "false", k
            assert (b["resale_price_min"], b["resale_price_max"], b["resale_floor_area_sqm"]) \
                == (a["hdb_min"], a["hdb_max"], a["hdb_area"]), k
