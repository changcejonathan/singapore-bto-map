"""Block 4c: the policy lookup, the required-slot check and the release-state values.

Inputs are copies of the repo's real curated and built policy files in a temp root, edited
per case; the slot lists and may_be_logged_missing come from the real settings.yaml.
"""
import csv
import shutil

import pytest
from conftest import REPO

from pipeline import required, run
from pipeline.config import load_settings
from pipeline.policy import lookup

R = "2026-06"
ROSTER = [{"project_name": n, "classification": c} for n, c in [
    ("Sembawang Portico", "Standard"), ("Kebun Baru Ridge", "Plus"), ("Berlayar Rise", "Prime")]]


def write(path, columns, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        return r.fieldnames, list(r)


@pytest.fixture
def root(tmp_path):
    for rel in ["data/curated/policy_mapping.csv", "data/curated/site_locations.csv",
                "data/curated/site_plan_units.csv", "docs/LEARNINGS.md"]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, tmp_path / rel)
    shutil.copytree(REPO / "data" / "processed" / "policy", tmp_path / "data" / "processed" / "policy")
    (tmp_path / "config" / "releases" / R).mkdir(parents=True)
    return tmp_path


def edit_mapping(root, domain, **changes):
    path = root / "data" / "curated" / "policy_mapping.csv"
    cols, rows = read(path)
    for r in rows:
        if (r["release"], r["domain"]) == (R, domain):
            r.update(changes)
    write(path, cols, rows)


def interim(rates_final=True):
    rates = [{"as_at": "2026-06-24", "final": "true" if rates_final else "false"}]
    return {"project_roster": ROSTER, "supply_pricing": [{}], "hdb_resale_comparables": [{}],
            "subsidy_recovery": [{"project_name": "Kebun Baru Ridge", "subsidy_recovery_pct": "8"},
                                 {"project_name": "Berlayar Rise", "subsidy_recovery_pct": "14"}],
            "income_ceilings": [{}], "application_rates": rates}


def statuses(root, state="closed", data=None):
    out, checks = required.check(root, R, state, load_settings(REPO), data or interim())
    return {s.slot: s for s in out}, checks


# ---------------------------------------------------------------- lookup

def test_mop_through_classification(root):
    assert lookup.mop_years(root, R, "Standard") == 5
    assert lookup.mop_years(root, R, "Plus") == lookup.mop_years(root, R, "Prime") == 10
    assert lookup.classification_rule(root, R, "Standard")["subsidy_recovery"] == "none"


def test_unconfirmed_or_blank_mapping_is_not_looked_up(root):
    edit_mapping(root, "classification_rules", checked_on="")
    with pytest.raises(lookup.PolicyLookupError, match="not confirmed"):
        lookup.mop_years(root, R, "Plus")
    edit_mapping(root, "classification_rules", policy_id="", checked_on="2026-11-06")
    with pytest.raises(lookup.PolicyLookupError, match="no policy_id"):
        lookup.mop_years(root, R, "Plus")


def test_unbuilt_policy_table(root):
    (root / "data" / "processed" / "policy" / "classification_rules.csv").unlink()
    with pytest.raises(lookup.PolicyLookupError, match="not built"):
        lookup.mop_years(root, R, "Plus")


# ---------------------------------------------------------------- required slots

def test_sites_missing_everything_else_filled(root):
    # no June site rows (the real file has June located and confirmed since 2026-11-07)
    for name in ("site_locations.csv", "site_plan_units.csv"):
        cols, _ = read(root / "data" / "curated" / name)
        write(root / "data" / "curated" / name, cols, [])
    s, checks = statuses(root)
    assert {k for k, v in s.items() if v.status == "missing"} == {"site_plan", "site_location"}
    assert s["classification_rules"].detail == "CLASSIFICATION_RULES_2024-10 (confirmed mapping)"
    assert s["application_rates"].detail == "final rates as at 2026-06-24"
    assert all(c.ok for c in checks)


def test_rates_required_only_when_closed_and_must_be_final(root):
    s, _ = statuses(root, "launched", interim(rates_final=False))
    assert "application_rates" not in s
    s, _ = statuses(root, "closed", interim(rates_final=False))
    assert s["application_rates"].status == "missing"
    assert "only provisional rates" in s["application_rates"].detail


def test_unconfirmed_policy_counts_as_missing(root):
    edit_mapping(root, "financing_rules", checked_on="")
    s, _ = statuses(root)
    assert s["financing_rules"].status == "missing" and "not confirmed" in s["financing_rules"].detail


def _locations(root, **extra):
    cols, _ = read(root / "data" / "curated" / "site_locations.csv")
    located = {"lat": "1.3", "lon": "103.8", "osm_id": "way/1", "outline_method": "osm_way",
               "osm_snapshot": "data/raw/osm/x.json"}
    write(root / "data" / "curated" / "site_locations.csv", cols,
          [{c: "" for c in cols} | {"release": R, "project_name": p["project_name"]} | located
           | extra for p in ROSTER])


def test_site_slots_filled_from_curated_rows(root):
    _locations(root, confirmed_by="me", confirmed_on="2026-11-06")
    data = interim()          # run puts the validated site_plan_units rows here
    data["site_plan"] = [{"release": R, "project_name": p["project_name"]} for p in ROSTER[:2]]
    s, _ = statuses(root, data=data)
    assert s["site_location"].status == "filled"
    assert s["site_plan"].status == "missing" and "['Berlayar Rise']" in s["site_plan"].detail


def test_proposed_site_location_is_missing_until_confirmed(root):
    """Block 5 gate (user, 2026-11-06): lat/lon and outline alone don't fill the slot."""
    _locations(root)
    s, _ = statuses(root)
    assert s["site_location"].status == "missing"
    assert "not confirmed" in s["site_location"].detail
    _locations(root, osm_snapshot="", confirmed_by="me", confirmed_on="2026-11-06")
    s, _ = statuses(root)
    assert s["site_location"].status == "missing"
    assert "without a point and outline" in s["site_location"].detail


MISSING = ["slot", "reason", "learnings_ref", "logged_on"]


def test_logged_missing_site_plan(root):
    (root / "docs" / "LEARNINGS.md").write_text("- **No site plan for 2026-06.**\n", encoding="utf-8")
    write(root / "config" / "releases" / R / "missing_slots.csv", MISSING,
          [{"slot": "site_plan", "reason": "HDB published none",
            "learnings_ref": "No site plan for 2026-06", "logged_on": "2026-11-06"}])
    s, checks = statuses(root)
    assert s["site_plan"].status == "logged_missing" and "HDB published none" in s["site_plan"].detail
    assert all(c.ok for c in checks)


@pytest.mark.parametrize("row, message", [
    ({"slot": "financing_rules"}, "may not be logged missing in state closed"),
    ({"slot": "site_plan", "learnings_ref": "nowhere in learnings"}, "not found in docs/LEARNINGS.md"),
    ({"slot": "site_plan", "logged_on": "6 Nov"}, "is not YYYY-MM-DD"),
    ({"slot": "application_rates"}, "listed in missing_slots.csv but filled"),
])
def test_bad_missing_slots_rows_fail(root, row, message):
    (root / "docs" / "LEARNINGS.md").write_text("ref here\n", encoding="utf-8")
    base = {"reason": "r", "learnings_ref": "ref here", "logged_on": "2026-11-06"}
    write(root / "config" / "releases" / R / "missing_slots.csv", MISSING, [base | row])
    _, checks = statuses(root)
    assert not checks[0].ok and message in checks[0].detail


# ---------------------------------------------------------------- site_plan rules

def site_plan_inputs():
    from pipeline import catalogue
    cat = catalogue.load(REPO)
    plan = [r for r in read(REPO / "data" / "curated" / "site_plan_units.csv")[1]
            if r["release"] == "2026-11"]
    slots = {s: read(REPO / "data" / "interim" / "2026-11" / f"{s}.csv")[1]
             for s in ("project_roster", "supply_pricing")}
    return cat, plan, slots


def test_keyed_2026_11_site_plan_passes_every_rule():
    from pipeline.validate.rules import run_slot_rules
    cat, plan, slots = site_plan_inputs()
    checks = run_slot_rules("site_plan", cat.slots["site_plan"], plan, slots, {})
    assert all(c.ok for c in checks), [c for c in checks if not c.ok]
    total = next(c for c in checks if c.rule.startswith("sums_match"))
    assert "(total 7964)" in total.detail
    assert {r["storeys"] for r in plan} >= {"26/30", "7/30"}          # stored as printed
    assert sum(1 for r in plan if r["tenure"] == "rental" and not r["flat_type"]) == 5


def test_sums_match_both_ways_and_scope():
    from pipeline.validate.rules import sums_match
    cat, plan, slots = site_plan_inputs()
    rule = next(r for r in cat.slots["site_plan"]["validation"] if r["rule"] == "sums_match")
    first_merpati = next(r for r in plan if r["project_name"] == "Merpati Meadow")
    fewer = [r for r in plan if r is not first_merpati]
    ok, detail = sums_match("site_plan", rule, fewer, slots)
    assert not ok and "Merpati Meadow" in detail                     # plan short of Annex A
    one_project = [r for r in plan if r["project_name"] == "Plantation Dew"]
    ok, detail = sums_match("site_plan", rule, one_project, slots)   # others out of scope
    assert ok, detail
    unscoped = {k: v for k, v in rule.items() if k != "scope"}
    ok, detail = sums_match("site_plan", unscoped, one_project, slots)
    assert not ok and "Bayshore Oasis" in detail                     # Annex A side checked too


def test_blank_flat_type_only_for_rental_and_storeys_pattern():
    from pipeline.validate.rules import run_slot_rules
    cat, plan, slots = site_plan_inputs()
    bad = [dict(r) for r in plan]
    home = next(r for r in bad if r["tenure"] == "home_ownership")
    home["flat_type"], home["storeys"] = "", "30 storeys"
    failed = {c.rule.split()[0] for c in run_slot_rules("site_plan", cat.slots["site_plan"], bad,
                                                        slots, {}) if not c.ok}
    assert {"required_if", "pattern"} <= failed


# ---------------------------------------------------------------- release state

STATUS = [{"state": "launched", "effective_date": "2026-06-17"},
          {"state": "closed", "effective_date": "2026-06-24"}]


def test_rates_status_and_recovery(root):
    rates_status, recovery, checks, notes = run.release_state(root, R, "closed", STATUS, interim())
    assert rates_status == "final"
    assert recovery == {"Plus": "per_project", "Prime": "per_project", "Standard": "none"}
    assert all(c.ok for c in checks) and len(checks) == 2
    rates_status, *_ = run.release_state(root, R, "launched", STATUS[:1], interim(False))
    assert rates_status == "provisional"


def test_recovery_must_agree_with_table_2(root):
    data = interim()
    data["subsidy_recovery"] = data["subsidy_recovery"][:1]      # Berlayar Rise without a pct
    _, _, checks, _ = run.release_state(root, R, "closed", STATUS, data)
    bad = [c for c in checks if not c.ok]
    assert len(bad) == 1 and "Berlayar Rise" in bad[0].detail


def test_final_rates_must_match_the_closed_date(root):
    late = [dict(STATUS[0]), {"state": "closed", "effective_date": "2026-06-25"}]
    _, _, checks, _ = run.release_state(root, R, "closed", late, interim())
    assert not next(c for c in checks if c.rule.startswith("final as_at")).ok


def test_unconfirmed_classification_leaves_status_blank(root):
    edit_mapping(root, "classification_rules", checked_on="")
    _, recovery, checks, notes = run.release_state(root, R, "closed", STATUS, interim())
    assert recovery is None and any("left blank" in n for n in notes)
