"""Validation rules, project IDs and the real-snapshot run (skipped without data/raw/)."""
import pytest
from conftest import REPO

from pipeline import run
from pipeline.tables import launch
from pipeline.validate import rules


def test_unique_key_and_min_le_max():
    rows = [{"a": "1", "lo": "5", "hi": "4"}, {"a": "1", "lo": "1", "hi": "2"}]
    assert rules.unique_key("s", {"fields": ["a"]}, rows, {})[0] is False
    ok, detail = rules.min_le_max("s", {"min": "lo", "max": "hi"}, rows, {})
    assert not ok and "('5', '4')" in detail


def test_blank_is_skipped_but_required_if_catches_it():
    rows = [{"no": "false", "price": ""}, {"no": "true", "price": ""}]
    assert rules.positive_int("s", {"field": "price"}, rows, {})[0]
    ok, _ = rules.required_if("s", {"field": "price", "when_field": "no", "when_value": False},
                              rows, {})
    assert not ok


def test_covers_is_two_way_and_honours_where():
    mine = [{"p": "A", "c": "Plus"}]
    target = [{"p": "A", "c": "Plus"}, {"p": "B", "c": "Standard"}, {"p": "C", "c": "Prime"}]
    rule = {"fields": ["p"], "target_slot": "t", "target_fields": ["p"],
            "where": {"c": ["Plus", "Prime"]}}
    ok, detail = rules.covers("s", rule, mine, {"t": target})
    assert not ok and "('C',)" in detail
    ok, _ = rules.covers("s", rule, mine + [{"p": "C", "c": "Prime"}], {"t": target})
    assert ok


def test_sum_equals_release_total():
    roster = [{"release": "r", "total": "10"}, {"release": "r", "total": "10"}]
    supply = [{"release": "r", "units": "4"}, {"release": "r", "units": "5"}]
    rule = {"field": "total", "target_slot": "sp", "target_field": "units", "group_by": ["release"]}
    ok, detail = rules.sum_equals("roster", rule, roster, {"sp": supply})
    assert not ok and "10 != sp units sum 9" in detail


def test_project_ids_follow_annex_a_order_within_town():
    roster = [{"project_name": n, "town": t} for n, t in
              [("Brook", "Sembawang"), ("Portico", "Sembawang"), ("Rise", "Bukit Merah")]]
    supply = [{"project_name": n} for n in ["Portico", "Portico", "Rise", "Brook"]]
    assert launch.project_ids("2026-06", roster, supply) == {
        "Portico": "2026-06_SEMBAWANG_1", "Rise": "2026-06_BUKIT-MERAH_1",
        "Brook": "2026-06_SEMBAWANG_2"}


def test_project_ids_reject_unmatched_names():
    with pytest.raises(launch.TableError):
        launch.project_ids("r", [{"project_name": "A", "town": "T"}], [{"project_name": "B"}])


REAL = {"2026-06": ("annex_a.pdf", [1, 7, 28, 21], "June 2026"),
        "2026-11": ("annex_a_2026-11-06T0211.pdf", [1, 7, 31, 21], "November 2026"),
        "2026-02": ("annex_a_2026-11-06T0212.pdf", [1, 6, 22, 17], "February 2026")}


@pytest.mark.parametrize("release", sorted(REAL))
def test_real_run_passes_every_check(release):
    raw_file, counts, label = REAL[release]
    if not (REPO / "data" / "raw" / "hdb" / release / "launch" / raw_file).exists():
        pytest.skip("raw snapshots not present")
    from pipeline import catalogue
    from pipeline.sources import read_csv
    cat = catalogue.load(REPO)
    extracts, matches, _ = run.extract_all(REPO, release, cat)
    interim, logs, checks, _ = run.validate(cat, extracts, matches)
    failed = [c for c in checks if not c.ok]
    assert not failed, failed
    status = read_csv(REPO / "config" / "releases" / release / "status.csv")[1]
    tables = launch.build(release, status, interim, cat.tables)
    assert [len(tables[t]) for t in run.LAUNCH_TABLES] == counts
    assert tables["releases"][0]["label"] == label
