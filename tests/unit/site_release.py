"""A small synthetic closed release that build_site builds, with the real config (slots.yaml,
settings.yaml, panel_facts.csv): used by test_build_site.py (2099-01, two made-up projects) and
by the stage-level OSM walk test in test_derived_sites.py (the June fixture roster, whose
derived site and walk tables it then replaces with the stage's own)."""
import json
import shutil

from conftest import REPO, write_status

from pipeline import catalogue, manifest, site_inputs
from pipeline.config import load_settings
from pipeline.sources import read_csv, write_csv

POLY = {"type": "Polygon", "coordinates": [[[103.8, 1.3], [103.801, 1.3], [103.801, 1.301],
                                            [103.8, 1.3]]]}
SITE = [103.8005, 1.3005]            # the site point in site_locations
EXIT = [103.802, 1.302]              # ALPHA MRT STATION Exit A
ROUTE = [SITE, [103.8007, 1.3006], [103.8015, 1.3012], [103.8019, 1.3019], EXIT]
EXITS_PATH = "data/raw/datagovsg/exits.geojson"
DATASETS = {"d_8b84c4ee58e3cfc0ece0d773c8ca6abc": "Resale dataset (test)",
            "d_b39d3a0871985372d7e1637193335da5": "Exits dataset (test)",
            "d_4765db0e87b9c86336792efe8a1f7a66": "Planning areas dataset (test)"}


def write_table(root, rel, table, rows, cat_tables):
    cols = cat_tables[table]["columns"]
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    write_csv(path, cols, [{c: "" for c in cols} | r for r in rows])


def write_release(repo, release, projects, label="Test release"):
    """Every file build_site reads for `release` (closed, launched a week before), passing every
    check. projects: two {project_id, town, project_name} dicts; the first is Standard with
    comparables, the second Plus with per-project subsidy recovery and none. Manifest rows are
    added to any already there."""
    for f in ("slots.yaml", "panel_facts.csv"):
        shutil.copy(REPO / "config" / f, repo / "config" / f)
    tables = catalogue.load(repo).tables
    w = lambda rel, t, rows: write_table(repo, rel, t, rows, tables)
    y = release[:4]
    write_status(repo / "config" / "releases" / release / "status.csv",
                 [("launched", f"{release}-05", "press_release", ""),
                  ("closed", f"{release}-12", "rates", "")])
    p = f"data/processed/{release}"
    d = f"data/processed/derived/{release}"
    (a, b) = projects
    ids = [a["project_id"], b["project_id"]]
    w(f"{p}/releases.csv", "releases", [{"release": release, "label": label,
                                         "state": "closed", "launch_date": f"{release}-05",
                                         "release_total_units": "300", "rates_status": "final"}])
    w(f"{p}/projects.csv", "projects", [
        {"project_id": a["project_id"], "release": release, "town": a["town"],
         "project_name": a["project_name"], "classification": "Standard",
         "subsidy_recovery_status": "none"},
        {"project_id": b["project_id"], "release": release, "town": b["town"],
         "project_name": b["project_name"], "classification": "Plus",
         "subsidy_recovery_status": "per_project", "subsidy_recovery_pct": "8"}])
    w(f"{p}/flat_types.csv", "flat_types", [
        {"project_id": pid, "flat_type": "4-room", "flat_type_printed": "4-room", "lease_years": "99",
         "units": "150", "floor_area_sqm": "93", "internal_floor_area_sqm": "90",
         "price_min": "400000", "price_max": "500000", "est_wait_months": "49/54",
         "white_option": "true", "white_price_reduction_sgd": "10000"} for pid in ids])
    rate = lambda x, cls, applicants, r: {
        "release": release, "as_at": f"{release}-12", "final": "true",
        "section": "3-Room and Bigger BTO Flats", "town": x["town"],
        "projects_printed": f"{x['town']} ▪ {x['project_name']} ({cls})",
        "flat_type_printed": "4-Room", "units": "150", "applicants": applicants,
        "applicant_group": "First-Timer Families", "rate": r, "is_median": "false"}
    w(f"{p}/application_rates.csv", "application_rates", [
        rate(a, "Standard", "300", "2.0"), rate(b, "Plus", "120", "0.9"),
        {"release": release, "as_at": f"{release}-12", "final": "true",
         "section": "3-Room and Bigger BTO Flats",
         "applicant_group": "First-Timer Families", "rate": "1.4", "is_median": "true"}])
    interim = repo / "data" / "interim" / release
    interim.mkdir(parents=True, exist_ok=True)
    write_csv(interim / "application_rates.csv",
              ["as_at", "section", "town", "flat_type_printed", "project_names", "is_median"],
              [{"as_at": f"{release}-12", "section": "3-Room and Bigger BTO Flats",
                "town": x["town"], "flat_type_printed": "4-Room",
                "project_names": x["project_name"], "is_median": "false"} for x in (a, b)])
    w(f"{p}/hdb_resale_comparables.csv", "hdb_resale_comparables", [
        {"project_id": ids[0], "flat_type": "4-room", "no_comparables": "false",
         "resale_price_min": "550000", "resale_price_max": "650000", "resale_floor_area_sqm": "93 sqm",
         "comparable_lease_note": "about 93 years", "comparable_remaining_lease_years": "93"},
        {"project_id": ids[1], "flat_type": "4-room", "no_comparables": "true"}])
    exits_path = EXITS_PATH
    (repo / exits_path).parent.mkdir(parents=True, exist_ok=True)
    (repo / exits_path).write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"STATION_NA": "ALPHA MRT STATION", "EXIT_CODE": "Exit A"},
         "geometry": {"type": "Point", "coordinates": EXIT}},
        {"type": "Feature", "properties": {"STATION_NA": "ALPHA LRT STATION", "EXIT_CODE": "Exit 1"},
         "geometry": {"type": "Point", "coordinates": [103.81, 1.31]}}]}), encoding="utf-8")
    (repo / site_inputs.PLANNING_FILE).write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"PLN_AREA_N": "ALPHA"},
         "geometry": {"type": "Polygon", "coordinates": [[[103.79, 1.29], [103.79, 1.32],
                                                          [103.82, 1.32], [103.82, 1.29], [103.79, 1.29]]]}}]}),
        encoding="utf-8")
    sources = {r["name"]: r for r in read_csv(REPO / "config" / "dataset_sources.csv")[1]}
    meta_rows = []
    for dataset_id, name in DATASETS.items():
        source = next(s for s in sources.values() if s["kind"] == "datagovsg_metadata"
                      and dataset_id in s["url"])
        path = f"data/raw/datagovsg/{source['name']}_{release}-01T0000.json"
        (repo / path).write_text(json.dumps({"code": 0, "data": {"name": name}}), encoding="utf-8")
        meta_rows.append({"path": path, "source_name": source["name"],
                          "source_url": source["url"], "retrieved_at": f"{release}-01T00:00:00+08:00"})
    write_csv(interim / "walk_to_mrt_detail.csv",
              ["project_id", "station_name", "exit_code", "walk_metres", "route"],
              [{"project_id": pid, "station_name": "ALPHA MRT STATION", "exit_code": "Exit A",
                "walk_metres": "400", "route": json.dumps(ROUTE)} for pid in ids])
    shutil.copy(REPO / "config" / "policy_sources.csv", repo / "config" / "policy_sources.csv")
    shutil.copy(REPO / "config" / "reference_sources.csv",
                repo / "config" / "reference_sources.csv")
    shutil.copy(REPO / "config" / "dataset_sources.csv", repo / "config" / "dataset_sources.csv")
    links = load_settings(repo)["web"]["links"]
    resale_path = "data/raw/datagovsg/resale_x.csv"
    blank = {c: "" for c in manifest.FIELDS}
    before = read_csv(repo / "data" / "manifest.csv")[1]
    write_csv(repo / "data" / "manifest.csv", manifest.FIELDS, before + [
        {**blank, "path": f"data/raw/hdb/policy/{link['source_name']}_x.html",
         "source_name": link["source_name"], "source_url": link["url"]} for link in links] + [
        {**blank, "path": resale_path, "source_name": "resale_prices",
         "retrieved_at": f"{release}-02T03:07:44+08:00"},
        {**blank, "path": exits_path, "source_name": "mrt_station_exits", "retrieved_at": f"{release}-01",
         "sha256": manifest.sha256_file(repo / exits_path)},
        {**blank, "path": site_inputs.PLANNING_FILE, "source_name": "planning_area_boundary_2019_nosea",
         "retrieved_at": f"{int(y) - 1}-12-31",
         "sha256": manifest.sha256_file(repo / site_inputs.PLANNING_FILE)}] + [
        {**blank, **r, "sha256": manifest.sha256_file(repo / r["path"])} for r in meta_rows])
    write_csv(interim / "derived_inputs.csv", ["input", "path", "sha256"],
              [{"input": "resale_prices", "path": resale_path, "sha256": "x"},
               {"input": "mrt_station_exits", "path": exits_path, "sha256": "x"},
               {"input": "osm_site_outlines", "path": "data/raw/osm/x.json", "sha256": "x"}])
    w(f"{d}/site_outlines.csv", "site_outlines", [
        {"project_id": pid, "outline": json.dumps(POLY), "outline_method": "osm_way",
         "osm_id": "way/1", "source_ref": "data/raw/osm/x.json"} for pid in ids])
    w(f"{d}/walk_to_mrt.csv", "walk_to_mrt", [
        {"project_id": pid, "station_name": "ALPHA MRT STATION", "exit_code": "Exit A",
         "walk_minutes": "5", "walk_metres": "400", "start_point": "site_point",
         "start_point_basis": "osm_outline_centroid_v3", "start_gap_m": "30",
         "source_ref": f"{exits_path}; data/raw/osm/x/osm_walk_network_x.json; "
                       f"data/raw/osm/x/osm_walk_barriers_x.json"} for pid in ids])
    w(f"{d}/resale_levels.csv", "resale_levels", [
        {"project_id": ids[0], "flat_type": "4-room", "resale_town": "ALPHA", "tier": "85+",
         "window_start": f"{int(y) - 2}-01", "window_end": f"{int(y) - 2}-12", "n": "40",
         "median": "600000", "q1": "580000", "q3": "620000", "min": "500000", "max": "700000"},
        {"project_id": ids[1], "flat_type": "4-room", "resale_town": "BETA", "tier": "none",
         "comparable_k": "0", "blank_reason": "No resale flats in Beta"}])
    w("data/curated/site_locations.csv", "site_locations", [
        {"release": release, "project_name": x["project_name"], "lat": "1.3005", "lon": "103.8005",
         "location_method": "osm_outline_centroid", "confirmed_by": "me",
         "confirmed_on": f"{release}-20"}
        for x in (a, b)])
    w("data/curated/policy_mapping.csv", "policy_mapping", [
        {"release": release, "domain": dom, "policy_id": pid, "checked_on": f"{release}-20"}
        for dom, pid in (("classification_rules", "CLASS_1"), ("income_ceilings", "IC_1"),
                         ("grant_tiers", "GT_1"))])
    w("data/processed/policy/classification_rules.csv", "classification_rules", [
        {"policy_id": "CLASS_1", "classification": c, "mop_years": yrs}
        for c, yrs in (("Standard", "5"), ("Plus", "10"), ("Prime", "10"))])
    w("data/processed/policy/income_ceilings.csv", "income_ceilings", [
        {"policy_id": "IC_1", "category": "4-room", "ceiling_sgd": "14000"}])
    w("data/processed/policy/grant_tiers.csv", "grant_tiers", [
        {"policy_id": "GT_1", "scheme": "EHG", "band_seq": "1", "income_max_sgd": "1500",
         "income_basis": "Average monthly household income", "amount_sgd": "120000"}])
    w("data/processed/policy/policy_registry.csv", "policy_registry", [
        {"policy_id": "IC_1", "domain": "income_ceilings", "effective_from": f"{int(y) - 1}-08-24",
         "source_url": "https://example.org/a.pdf", "retrieved_at": f"{release}-06",
         "notes": "equals the 'Revised' row of x.pdf Table A1"},
        {"policy_id": "GT_1", "domain": "grant_tiers", "source_url": "https://example.org/g.pdf",
         "retrieved_at": f"{release}-06"}])
    write_csv(interim / "checks.csv", ["slot", "rule", "ok", "detail"],
              [{"slot": "x", "rule": "y", "ok": "pass", "detail": ""}])
    write_csv(interim / "required_slots.csv", ["state", "slot", "status", "detail"],
              [{"state": "closed", "slot": "site_plan", "status": "filled", "detail": ""}])
    return repo
