"""Block 5: build_site on a small synthetic release (2099-01, closed, two projects) that passes
every check, with the real config (slots.yaml, settings.yaml, panel_facts.csv). The coverage
test fails if any fact registered in panel_facts.csv is missing from the output. The release is
written by site_release.write_release."""
import json
import re
import shutil

import pytest
from conftest import REPO, write_status
from site_release import DATASETS, EXIT, EXITS_PATH, POLY, ROUTE, SITE, write_release

from pipeline import build_site, catalogue, manifest, site_inputs
from pipeline.sources import read_csv, write_csv

R = "2099-01"


def build(root):
    return build_site.build(root, say=lambda s: None, smoke=False)


@pytest.fixture
def site(repo):
    return write_release(repo, R, [
        {"project_id": f"{R}_ALPHA_1", "town": "Alpha", "project_name": "Alpha Rise"},
        {"project_id": f"{R}_BETA_1", "town": "Beta", "project_name": "Beta Vale"}],
        label="January 2099")


def doc(root):
    return json.loads((root / "web" / "data" / f"{R}.json").read_text(encoding="utf-8"))


def test_every_registered_fact_is_in_the_output(site):
    assert build(site) == 0
    d = doc(site)
    facts = catalogue.load(site).panel_facts
    assert build_site.coverage(d, facts, "closed") == []
    # and the registered facts really are there, typed
    a = d["projects"][0]
    assert a["classification_rules"] == {"policy_id": "CLASS_1", "mop_years": 5}
    assert a["walk_to_mrt"]["start_point_basis"] == "osm_outline_centroid_v3"
    assert a["flat_types"][0]["est_wait_months"] == "49/54"          # verbatim text
    assert a["flat_types"][0]["price_min"] == 400000
    assert a["flat_types"][0]["white_option"] is True
    assert a["site_outlines"]["outline"] == POLY
    assert d["projects"][1]["resale_levels"][0]["median"] is None   # blank is null, never 0
    assert d["projects"][1]["projects"]["subsidy_recovery_pct"] == 8
    releases = json.loads((site / "web/data/releases.json").read_text(encoding="utf-8"))
    assert releases["releases"] == [{"release": R, "label": "January 2099", "state": "closed",
                                     "launch_date": "2099-01-05"}]
    assert any("OpenStreetMap" in a for a in releases["attribution"])


def _numeric_fields(d, types):
    """[(table, field, value)] for every field in a release JSON whose column is declared int
    or decimal, wherever build_site places that table."""
    out = []
    for p in d["projects"]:
        for t, rec in p.items():
            for r in (rec if isinstance(rec, list) else [rec] if isinstance(rec, dict) else []):
                out += [(t, f, v) for f, v in r.items() if types.get((t, f)) in catalogue.NUMERIC_TYPES]
    for t in ("application_rates", "rate_pools"):
        for r in d.get(t, []):
            out += [(t, f, v) for f, v in r.items() if types.get((t, f)) in catalogue.NUMERIC_TYPES]
    for t, ref in d["reference"].items():
        for r in ref["rows"]:
            out += [(t, f, v) for f, v in r.items() if types.get((t, f)) in catalogue.NUMERIC_TYPES]
    return out


def test_numbers_are_converted_by_their_declared_column_type(site):
    """Panel gap G1 (2026-11-29): comparable_k reached the page as the text "0", because a value
    was converted by the display format of the last fact naming its field."""
    assert build(site) == 0
    d = doc(site)
    beta = d["projects"][1]["resale_levels"][0]
    assert beta["comparable_k"] == 0 and isinstance(beta["comparable_k"], int)
    assert d["projects"][0]["walk_to_mrt"]["walk_minutes"] == 5
    assert d["projects"][0]["flat_types"][0]["white_price_reduction_sgd"] == 10000
    assert d["reference"]["grant_tiers"]["rows"][0]["band_seq"] == 1
    types = catalogue.column_types(catalogue.load(site))
    fields = _numeric_fields(d, types)
    assert {("resale_levels", "comparable_k"), ("walk_to_mrt", "walk_metres")} <= {
        (t, f) for t, f, _ in fields}
    bad = [(t, f, v) for t, f, v in fields
           if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)))]
    assert bad == []
    assert d["projects"][0]["flat_types"][0]["est_wait_months"] == "49/54"   # text stays text


def test_value_in_an_int_column_that_is_not_a_whole_number_stops_the_build(site):
    path = site / "data/processed/derived" / R / "walk_to_mrt.csv"
    head, rows = read_csv(path)
    write_csv(path, head, [{**r, "walk_minutes": "5.5"} for r in rows])
    with pytest.raises(build_site.BuildError, match=r"walk_to_mrt.walk_minutes: '5.5' is declared int"):
        build(site)


def test_numeric_fact_on_a_column_with_no_numeric_type_stops_the_build(site):
    path = site / "config" / "panel_facts.csv"
    head, rows = read_csv(path)
    write_csv(path, head, [{**r, "format": "int"} if r["fact_id"] == "project_name" else r
                           for r in rows])
    with pytest.raises(build_site.BuildError,
                       match=r"numeric format.*project_name: projects.project_name \("):
        build(site)


def test_column_types_are_declared_once():
    cat = catalogue.load(REPO)
    types = catalogue.column_types(cat)
    assert types[("resale_levels", "comparable_k")] == "int"           # the table's own types
    assert types[("hdb_resale_comparables", "comparable_remaining_lease_years")] == "int"  # slot
    tables = {"resale_levels": {**cat.tables["resale_levels"], "types": {"flat_type": "int"}}}
    slot_types, _ = catalogue._slot_field_types(cat.slots)
    problems = catalogue._check_table_types("resale_levels", tables["resale_levels"],
                                            {"int", "text"}, slot_types)
    assert any("declare a type once" in p for p in problems)


@pytest.mark.parametrize("drop", ["walk_to_mrt.walk_minutes", "flat_types.price_max",
                                  "resale_levels.median", "releases.rates_status",
                                  "reference.grant_tiers", "application_rates.rate"])
def test_coverage_fails_when_a_registered_fact_is_missing(site, drop):
    build(site)
    d = doc(site)
    table, field = drop.split(".")
    if table == "reference":
        del d["reference"][field]
    elif table == "releases":
        del d["releases"][field]
    elif table == "application_rates":
        del d["application_rates"][0][field]
    else:
        for p in d["projects"]:
            rec = p[table]
            for r in (rec if isinstance(rec, list) else [rec]):
                del r[field]
    missing = build_site.coverage(d, catalogue.load(site).panel_facts, "closed")
    assert missing and all(field in m for m in missing)


def test_only_registered_fields_and_keys_are_written(site):
    """Design rule 1: build_site copies registered facts; it adds no field of its own."""
    build(site)
    d = doc(site)
    want = build_site.facts_for(catalogue.load(site).panel_facts, "closed")
    assert set(d["projects"][0]["walk_to_mrt"]) == set(want["walk_to_mrt"])
    assert "route_source" not in d["projects"][0]["walk_to_mrt"]
    assert set(d["projects"][0]["flat_types"][0]) == set(want["flat_types"]) | {"flat_variant"} | {"floor_area_sqm"}


def test_release_with_a_missing_slot_is_not_built(site):
    write_csv(site / "data/interim" / R / "required_slots.csv", ["state", "slot", "status", "detail"],
              [{"state": "closed", "slot": "site_location", "status": "missing", "detail": "x"}])
    stale = site / "web" / "data" / f"{R}.json"
    stale.parent.mkdir(parents=True, exist_ok=True)
    stale.write_text("{}", encoding="utf-8")
    assert build(site) == 2
    assert not stale.exists()
    releases = json.loads((site / "web/data/releases.json").read_text(encoding="utf-8"))
    assert releases["releases"] == []


def test_release_with_a_failed_check_is_not_built(site):
    write_csv(site / "data/interim" / R / "checks.csv", ["slot", "rule", "ok", "detail"],
              [{"slot": "x", "rule": "y", "ok": "FAIL", "detail": ""}])
    assert build(site) == 2


def test_toggle_keeps_the_three_most_recent_launched(site):
    for r, day in (("2098-02", "2098-02-04"), ("2098-06", "2098-06-17"), ("2098-11", "2098-11-04")):
        write_status(site / "config" / "releases" / r / "status.csv",
                     [("launched", day, "press_release", "")])
    got = [r for r, _, _ in build_site.toggle_releases(site, catalogue.load(site).settings)]
    assert got == ["2099-01", "2098-11", "2098-06"]


# ---------------------------------------------------------------- block 6: page data

def site_file(root, name):
    return json.loads((root / "web" / "data" / name).read_text(encoding="utf-8"))


def test_walk_route_is_split_into_legs(site):
    assert build(site) == 0
    r = doc(site)["projects"][0]["walk_routes"]
    assert r["start_leg"]["coordinates"] == ROUTE[:2]
    assert r["network_route"]["coordinates"] == ROUTE[1:-1]
    assert r["end_leg"]["coordinates"] == ROUTE[-2:]


def _routes(root, route):
    write_csv(root / "data/interim" / R / "walk_to_mrt_detail.csv",
              ["project_id", "station_name", "exit_code", "walk_metres", "route"],
              [{"project_id": pid, "station_name": "ALPHA MRT STATION", "exit_code": "Exit A",
                "walk_metres": "400", "route": json.dumps(route)}
               for pid in (f"{R}_ALPHA_1", f"{R}_BETA_1")])


def test_walk_route_with_a_one_point_network_part_is_a_zero_length_line(site):
    # an OSM walk whose start and exit snap to the same network point (Bayshore Sails, 2026-11)
    mid = [103.8012, 1.3011]
    _routes(site, [SITE, mid, EXIT])
    assert build(site) == 0
    r = doc(site)["projects"][0]["walk_routes"]
    assert r["start_leg"]["coordinates"] == [SITE, mid]
    assert r["network_route"] == {"type": "LineString", "coordinates": [mid, mid]}
    assert r["end_leg"]["coordinates"] == [mid, EXIT]


def test_data_value_with_no_wording_row_stops_the_build(site):
    path = site / "data/processed/derived" / R / "walk_to_mrt.csv"
    text = path.read_text(encoding="utf-8")
    assert text.count("osm_outline_centroid_v3") == 2
    path.write_text(text.replace("osm_outline_centroid_v3", "new_basis", 1), encoding="utf-8")
    with pytest.raises(build_site.BuildError,
                       match=r"no wording row in panel_facts.csv: \['walk_mrt_start: new_basis'\]"):
        build(site)


def _set_approvals(root, unapproved=()):
    """The test copy of panel_facts.csv with every row approved except `unapproved`, so these
    tests check the gate, not whether the real file has rows awaiting the user's approval."""
    path = root / "config" / "panel_facts.csv"
    head, rows = read_csv(path)
    rows = [{**r, "approval": "not approved" if r["fact_id"] in unapproved else "approved test"}
            for r in rows]
    write_csv(path, head, rows)


def _unapprove(root, fact_id):
    _set_approvals(root, {fact_id})


def test_publish_refuses_unapproved_wording_and_writes_nothing(site):
    _unapprove(site, "walk_speed")
    with pytest.raises(build_site.BuildError,
                       match=r"--publish: 1 panel_facts rows not approved; nothing written: "
                             r"walk_speed$"):
        build_site.build(site, say=lambda s: None, smoke=False, publish=True)
    assert not (site / "web" / "data").exists()


def test_plain_build_notes_unapproved_wording_and_builds(site):
    _unapprove(site, "walk_speed")
    said = []
    assert build_site.build(site, say=said.append, smoke=False) == 0
    assert "  NOTE  1 panel_facts rows not approved yet: walk_speed" in said
    assert (site / "web" / "data" / f"{R}.json").exists()


def test_publish_builds_when_every_row_is_approved(site):
    _set_approvals(site)
    assert build_site.build(site, say=lambda s: None, smoke=False, publish=True) == 0
    assert (site / "web" / "data" / f"{R}.json").exists()


def test_value_wording_lists_every_page_lookup_by_a_data_value():
    # say(id, vars, <not a quoted string>) in the page looks the wording up by a data value
    js = (REPO / "web" / "panel.js").read_text(encoding="utf-8")
    looked_up = set(re.findall(r"say\('(\w+)',\s*\{[^}]*\},\s*[^'\s)]", js))
    assert looked_up == set(build_site.VALUE_WORDING)
    wording = build_site.wording_json(catalogue.load(REPO).panel_facts)
    assert all(isinstance(wording[f]["wording"], dict) for f in build_site.VALUE_WORDING)


def test_walk_route_of_two_points_fails(site):
    _routes(site, [SITE, EXIT])
    with pytest.raises(build_site.BuildError, match="walk route has 2 points, expected at least 3"):
        build(site)


@pytest.mark.parametrize("bad", ["start", "end"])
def test_walk_route_must_start_at_the_site_and_end_at_the_exit(site, bad):
    route = [list(p) for p in ROUTE]
    route[0 if bad == "start" else -1] = [103.9, 1.4]
    write_csv(site / "data/interim" / R / "walk_to_mrt_detail.csv",
              ["project_id", "station_name", "exit_code", "walk_metres", "route"],
              [{"project_id": f"{R}_ALPHA_1", "station_name": "ALPHA MRT STATION", "exit_code": "Exit A",
                "walk_metres": "400", "route": json.dumps(route)},
               {"project_id": f"{R}_BETA_1", "station_name": "ALPHA MRT STATION", "exit_code": "Exit A",
                "walk_metres": "400", "route": json.dumps(ROUTE)}])
    with pytest.raises(build_site.BuildError, match=bad):
        build(site)


def test_median_rows_are_never_written_and_pools_name_projects(site):
    assert build(site) == 0
    d = doc(site)
    assert len(d["application_rates"]) == 2
    assert all("is_median" not in r for r in d["application_rates"])
    assert [p["project_ids"] for p in d["rate_pools"]] == [[f"{R}_ALPHA_1"], [f"{R}_BETA_1"]]
    assert d["rate_pools"][0]["flat_types"] == ["4-room"]          # the units_match_supply pool


# ---------------------------------------------------------------- panel gap G3: one rates date

def _add_rates_snapshot(root, as_at, final):
    """Another rates snapshot in the processed and interim tables, copying the fixture's rows."""
    proc = root / "data/processed" / R / "application_rates.csv"
    head, rows = read_csv(proc)
    write_csv(proc, head, rows + [{**r, "as_at": as_at, "final": final}
                                  for r in rows if r["as_at"] == f"{R}-12"])
    inter = root / "data/interim" / R / "application_rates.csv"
    head, rows = read_csv(inter)
    write_csv(inter, head, rows + [{**r, "as_at": as_at} for r in rows if r["as_at"] == f"{R}-12"])


def _set(root, rel, **values):
    path = root / rel
    head, rows = read_csv(path)
    write_csv(path, head, [{**r, **values} for r in rows])


def _launched(root):
    write_status(root / "config" / "releases" / R / "status.csv",
                 [("launched", f"{R}-05", "press_release", "")])
    _set(root, f"data/processed/{R}/releases.csv", state="launched", rates_status="provisional")
    _set(root, f"data/processed/{R}/application_rates.csv", final="false")


def test_closed_release_writes_only_its_final_rates(site):
    _add_rates_snapshot(site, f"{R}-08", "false")                    # an earlier provisional
    assert build(site) == 0
    d = doc(site)
    assert {r["as_at"] for r in d["application_rates"]} == {f"{R}-12"}
    assert all(r["final"] is True for r in d["application_rates"])
    assert {r["as_at"] for r in d["rate_pools"]} == {f"{R}-12"}
    assert len(d["application_rates"]) == 2
    # the processed table keeps both snapshots
    rows = read_csv(site / "data/processed" / R / "application_rates.csv")[1]
    assert {r["as_at"] for r in rows} == {f"{R}-08", f"{R}-12"}


def test_launched_release_writes_only_its_newest_rates(site):
    _launched(site)
    _add_rates_snapshot(site, f"{R}-08", "false")
    assert build(site) == 0
    d = doc(site)
    assert {r["as_at"] for r in d["application_rates"]} == {f"{R}-12"}
    assert all(r["final"] is False for r in d["application_rates"])


def test_launched_release_with_no_rates_yet_builds(site):
    _launched(site)
    path = site / "data/processed" / R / "application_rates.csv"
    write_csv(path, read_csv(path)[0], [])
    assert build(site) == 0
    assert doc(site)["application_rates"] == [] and doc(site)["rate_pools"] == []


def test_launched_release_whose_newest_rates_are_final_stops_the_build(site):
    _launched(site)
    _set(site, f"data/processed/{R}/application_rates.csv", final="true")
    with pytest.raises(build_site.BuildError, match="launched, but a rates row is final"):
        build(site)


def test_closed_release_with_no_final_rates_stops_the_build(site):
    _set(site, f"data/processed/{R}/application_rates.csv", final="false")
    with pytest.raises(build_site.BuildError, match="closed, but no final application rates"):
        build(site)


def test_rates_logged_unpublished_stop_the_build(site):
    _set(site, f"data/processed/{R}/releases.csv", rates_status="unpublished")
    with pytest.raises(build_site.BuildError, match="logged as unpublished.*no rule for this case"):
        build(site)


def test_rates_check():
    one = {"as_at": "2099-01-12", "final": True}
    pool = {"as_at": "2099-01-12"}
    assert build_site.rates_gaps({"application_rates": [one], "rate_pools": [pool]}, "closed") == []
    two = {"application_rates": [one, {**one, "as_at": "2099-01-08"}], "rate_pools": [pool]}
    assert any("2 as-at dates" in g for g in build_site.rates_gaps(two, "closed"))
    assert build_site.rates_gaps({"application_rates": [{**one, "final": False}],
                                  "rate_pools": [pool]}, "closed") == [
        "closed, but not every rates row is final"]
    assert build_site.rates_gaps({"application_rates": [], "rate_pools": []}, "launched") == []
    assert build_site.rates_gaps({"application_rates": [], "rate_pools": []}, "closed") != []


# ---------------------------------------------------------------- panel gap G2: stated reasons

def test_resale_row_with_a_reason_and_no_figures_builds(site):
    assert build(site) == 0
    beta = doc(site)["projects"][1]["resale_levels"][0]
    assert beta["blank_reason"] == "No resale flats in Beta" and beta["comparable_k"] == 0


@pytest.mark.parametrize("values, problem", [
    ({"tier": "reference", "ref_n": "4", "ref_median": "500000", "ref_median_lease_years": "80"},
     "tier 'reference', expected none"),
    ({"comparable_k": "2", "comparable_min": "500000", "comparable_max": "520000"},
     "comparable_k 2, expected 0"),
    ({"median": "600000"}, "figures ['median'] would be hidden")])
def test_resale_reason_can_never_hide_figures(site, values, problem):
    path = site / "data/processed/derived" / R / "resale_levels.csv"
    head, rows = read_csv(path)
    write_csv(path, head, [{**r, **values} if r["blank_reason"] else r for r in rows])
    with pytest.raises(build_site.BuildError, match=re.escape(problem)):
        build(site)


def test_resale_reason_check_allows_a_cca_row():
    # CCA rows have no resale flat type: tier and comparable_k blank, the reason stated
    cca = {"flat_type": "Community Care Apartment", "tier": None, "comparable_k": None,
           "blank_reason": "CCAs have no resale market"}
    assert build_site.resale_reason_gaps({"projects": [{"project_id": "x", "resale_levels": [cca]}]}) == []


def test_rate_pool_with_a_project_not_in_the_roster_fails(site):
    write_csv(site / "data/interim" / R / "application_rates.csv",
              ["as_at", "section", "town", "flat_type_printed", "project_names", "is_median"],
              [{"as_at": "2099-01-12", "section": "3-Room and Bigger BTO Flats", "town": t,
                "flat_type_printed": "4-Room", "project_names": n, "is_median": "false"}
               for t, n in (("Alpha", "Alpha Rise; Gamma Heights"), ("Beta", "Beta Vale"))])
    with pytest.raises(build_site.BuildError, match="Gamma Heights"):
        build(site)


def test_reference_tables_carry_their_dates_and_policy_id(site):
    assert build(site) == 0
    ref = doc(site)["reference"]
    assert ref["income_ceilings"]["policy_id"] == "IC_1"
    assert ref["income_ceilings"]["policy_registry"]["effective_from"] == "2098-08-24"
    assert ref["grant_tiers"]["policy_registry"]["effective_from"] is None     # blank stays null
    assert ref["grant_tiers"]["policy_mapping"] == {"exception_note": None}


def test_site_wide_files(site):
    assert build(site) == 0
    exits = site_file(site, "mrt_exits.json")
    assert exits == [{"station_name": "ALPHA MRT STATION", "exit_code": "Exit A",
                      "lat": EXIT[1], "lon": EXIT[0]}]                   # MRT only, as walks read
    areas = site_file(site, "planning_areas.json")
    ring = areas[0]["outline"]["coordinates"][0][0]
    assert areas[0]["name"] == "ALPHA" and site_inputs._shoelace(ring) < 0  # exterior clockwise
    releases = site_file(site, "releases.json")
    assert releases["site_links"][0]["link_id"] == "eligibility"


def test_site_link_needs_a_snapshot(site):
    links = {link["source_name"] for link in catalogue.load(site).settings["web"]["links"]}
    rows = read_csv(site / "data" / "manifest.csv")[1]
    write_csv(site / "data" / "manifest.csv", manifest.FIELDS,
              [r for r in rows if r["source_name"] not in links])
    with pytest.raises(build_site.BuildError, match="no snapshot"):
        build(site)


def test_wording_covers_every_fact_and_ui_text(site):
    assert build(site) == 0
    wording = site_file(site, "wording.json")
    facts = catalogue.load(site).panel_facts
    assert set(wording) == {f["fact_id"] for f in facts}
    assert wording["subsidy_recovery"]["wording"] == {"per_project": "{pct}%", "none": "None"}
    assert wording["project_name"] == {"label": "Project", "wording": None}
    assert wording["tiles_unavailable"]["wording"] == "Street map unavailable right now."


def test_dataset_credits_name_each_datagovsg_input_with_its_access_date(site):
    assert build(site) == 0
    credits = {c["dataset_name"]: c for c in doc(site)["dataset_credits"]}
    assert set(credits) == set(DATASETS.values())                    # OSM isn't a data.gov.sg input
    assert credits["Resale dataset (test)"]["accessed_on"] == "2099-01-02"
    assert credits["Resale dataset (test)"]["source"] == "data.gov.sg"
    assert credits["Resale dataset (test)"]["licence_url"] == "https://data.gov.sg/open-data-licence"


def _without(site, source_name):
    """Drop a source's snapshot file and manifest row."""
    head, rows = read_csv(site / "data" / "manifest.csv")
    for r in rows:
        if r["source_name"] == source_name:
            (site / r["path"]).unlink()
    write_csv(site / "data" / "manifest.csv", head,
              [r for r in rows if r["source_name"] != source_name])


def test_dataset_credit_needs_a_metadata_snapshot(site):
    _without(site, "resale_prices_metadata")
    with pytest.raises(build_site.BuildError, match="resale_prices: no dataset name"):
        build(site)


def test_site_inputs_are_written_from_raw_and_rebuilt_from_git_alone(site):
    """A fresh clone: no data/raw/, only the tracked site inputs and the manifest."""
    said = []
    assert build_site.build(site, say=said.append, smoke=False) == 0
    folder = site / site_inputs.DIR
    assert any("updated data/processed/site_inputs/" in s for s in said)
    assert sorted(p.name for p in folder.iterdir()) == [
        "dataset_names.csv", "inputs.csv", "mrt_exits.csv", "planning_areas.json"]
    out = {p.name: p.read_bytes() for p in (site / "web" / "data").iterdir()}
    said.clear()
    assert build_site.build(site, say=said.append, smoke=False) == 0
    assert not any("updated" in s for s in said)                      # unchanged: not rewritten
    shutil.rmtree(site / "data" / "raw")
    assert build(site) == 0
    assert {p.name: p.read_bytes() for p in (site / "web" / "data").iterdir()} == out


def test_tracked_site_input_must_match_its_manifest_row(site):
    assert build(site) == 0
    shutil.rmtree(site / "data" / "raw")
    path = site / "data" / "manifest.csv"
    head, rows = read_csv(path)
    write_csv(path, head, [{**r, "sha256": "0" * 64} if r["source_name"] == "mrt_station_exits"
                           else r for r in rows])
    with pytest.raises(build_site.BuildError, match="exits.geojson doesn't match its manifest row"):
        build(site)


def test_tracked_exits_must_come_from_the_file_the_walks_read(site):
    assert build(site) == 0
    shutil.rmtree(site / "data" / "raw")
    walk = site / "data" / "processed" / "derived" / R / "walk_to_mrt.csv"
    walk.write_text(walk.read_text(encoding="utf-8").replace(EXITS_PATH, "data/raw/datagovsg/other.geojson"),
                    encoding="utf-8")
    with pytest.raises(build_site.BuildError, match="wasn't derived from data/raw/datagovsg/other"):
        build(site)


def test_raw_file_that_differs_from_its_manifest_row_stops_the_build(site):
    (site / EXITS_PATH).write_text("{}", encoding="utf-8")
    with pytest.raises(build_site.BuildError, match="sha256 differs from its manifest row"):
        build(site)


def test_no_raw_and_no_tracked_copy_says_what_is_missing(site):
    (site / site_inputs.PLANNING_FILE).unlink()
    with pytest.raises(build_site.BuildError, match="planning_areas.json isn't there"):
        build(site)


def test_income_ceiling_version_not_tied_to_table_a1_stops_the_build(site):
    path = site / "data/processed/policy/policy_registry.csv"
    text = path.read_text(encoding="utf-8").replace("Table A1", "Table Z")
    path.write_text(text, encoding="utf-8")
    with pytest.raises(build_site.BuildError, match="Table A1"):
        build(site)


def test_preview_json_lists_the_preview_rows():
    cat = catalogue.load(REPO)
    root = REPO / "tests" / "fixtures" / "web" / "preview_root"
    d = build_site.preview_json(root, "9999-01", cat)
    assert [r["preview_seq"] for r in d["preview"]] == ["1", "2"]
    assert d["preview"][1]["project_name"] is None                   # blank stays null
    assert build_site.coverage(d, cat.panel_facts, "preview") == []
