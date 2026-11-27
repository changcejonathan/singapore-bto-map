"""Stage 5 of `run`: the derived tables and their checks (block 5).

- site_outlines: each located project's outline, read from the OSM snapshot its
  site_locations row pins (osm_snapshot + osm_id).
- site_location checks: the slots.yaml site_location rules on the release's site_locations
  rows with their outlines (confirmed_by / confirmed_on are left to the required-slot check,
  so an unconfirmed proposal is "missing", exit 2, not a failure); a point that isn't manual
  must still follow rule v3 from its outline; and the bounding roads (keyed) within the
  settings.yaml distance, from the roads snapshot. A road in road_check_exceptions passes with
  its detail starting "exception: " and the reason.
- walk_to_mrt: from the site point (settings.yaml walk_to_mrt.start), over the release's OSM
  walking-network snapshot (walk_network.py). A start gap above flag_start_gap_m is a REVIEW
  note, never a change to the figure. Each walk also gets one check: no crossing of an
  expressway or water without a mapped bridge or underpass (over the release's
  osm_walk_barriers snapshot, pinned like the network).
- resale_levels: pipeline/derived/resale_levels.py.

Inputs are pinned (user, 2026-11-06): a frozen release reads the snapshots in its frozen
inputs.csv; every other release reads settings.yaml input_pins, else the newest dataset
snapshots. The inputs used are returned for data/interim/<release>/derived_inputs.csv.
"""
import json

from pipeline import manifest, sites
from pipeline.clients import osm
from pipeline.derived import (
    inputs,
    resale_levels,
    site_location,
    walk_barriers,
    walk_network,
    walk_to_mrt,
)
from pipeline.sources import read_csv
from pipeline.validate.rules import Check, run_slot_rules

DERIVED_TABLES = ["site_outlines", "walk_to_mrt", "resale_levels"]
LEFT_TO_REQUIRED = {"required confirmed_by", "required confirmed_on"}


class Derived:
    def __init__(self):
        self.tables = {t: [] for t in DERIVED_TABLES}
        self.walk_detail = []
        self.walk_columns = walk_network.DETAIL_COLUMNS
        self.inputs = {}        # input name -> path
        self.checks = []
        self.notes = []
        self.site_rows = []     # for the check map


def _basis(row):
    """start_point_basis: a rule v3 point's location_method with '_v3' (user, 2026-11-09), or
    'manual'."""
    if row["location_method"] in site_location.V3_METHODS:
        return row["location_method"] + "_v3"
    return row["location_method"]


def _sites(root, release, projects, cat, d):
    """[site dicts] for located projects; adds checks to `d`."""
    path = site_location.curated_path(root)
    curated = {r["project_name"]: r for r in read_csv(path)[1] if r["release"] == release}
    by_name = {p["project_name"]: p for p in projects}
    located = [curated[n] for n in by_name if n in curated and curated[n]["lat"]
               and curated[n]["osm_snapshot"]]
    if not located:
        d.notes.append("site_location: no located project in site_locations.csv; walk_to_mrt "
                       "and site_outlines not built")
        return []
    out, snapshots, rule_rows = [], {}, []
    try:
        site_location.point_rule(cat.settings, release)
    except site_location.LocateError as e:
        d.checks.append(Check("site_location", "point rule", False, str(e)))
        return []
    for r in located:
        n, pid = r["project_name"], by_name[r["project_name"]]["project_id"]
        snap = r["osm_snapshot"]
        try:
            if snap not in snapshots:
                snapshots[snap] = osm.load(root, snap)
            el = next((e for e in snapshots[snap]["elements"]
                       if f"{e['type']}/{e['id']}" == r["osm_id"]), None)
            if el is None:
                raise osm.OSMError(f"{r['osm_id']} not in {snap}")
            if el.get("tags", {}).get("name") != n:
                raise osm.OSMError(f"{r['osm_id']} in {snap} is named "
                                   f"{el.get('tags', {}).get('name')!r}")
            shape = osm.element_geometry(el)
        except (osm.OSMError, manifest.ManifestError) as e:
            d.checks.append(Check("site_location", f"outline of {n}", False, str(e)))
            continue
        d.inputs.setdefault(f"osm_site_outlines {snap}", snap)
        # the point must still follow rule v3 unless it was set by hand
        case = ""
        if r["location_method"] != "manual":
            # rule v3: from the OSM outline alone (user, 2026-11-09)
            if r["location_method"] not in site_location.V3_METHODS:
                d.checks.append(Check("site_location", f"{n}: point follows rule v3", False,
                                      f"site_locations has location_method "
                                      f"{r['location_method']}; rule v3 takes the point from "
                                      f"the OSM outline: run locate"))
                continue
            try:
                lat, lon, method, case = site_location.v3_point(
                    shape, r["osm_id"], site_location.inside_tolerance(cat.settings))
            except site_location.LocateError as e:
                d.checks.append(Check("site_location", f"{n}: point follows rule v3", False,
                                      str(e)))
                continue
            same = ((f"{lat}", f"{lon}", method) ==
                    (str(float(r["lat"])), str(float(r["lon"])), r["location_method"]))
            d.checks.append(Check("site_location", f"{n}: point follows rule v3", same,
                                  f"{case}: {lat},{lon}" + ("" if same else
                                  f"; site_locations has {r['lat']},{r['lon']} "
                                  f"({r['location_method']}): run locate")))
        rule_rows.append({**r, "outline": shape})
        d.tables["site_outlines"].append({
            "project_id": pid, "outline": json.dumps(shape, separators=(",", ":")),
            "outline_method": r["outline_method"], "osm_id": r["osm_id"], "source_ref": snap})
        site = {"project_id": pid, "project_name": n, "lat": float(r["lat"]),
                "lon": float(r["lon"]), "outline": shape, "basis": _basis(r)}
        out.append(site)
        d.site_rows.append({**site, "case": case, "osm_id": r["osm_id"]})

    checks = run_slot_rules("site_location", cat.slots["site_location"], rule_rows,
                            {"project_roster": [{"release": release, "project_name": n}
                                                for n in by_name]}, {})
    for c in checks:
        if c.rule in LEFT_TO_REQUIRED:
            c = Check(c.slot, c.rule, True, f"left to the required-slot check ({c.detail})")
        d.checks.append(c)

    # bounding roads, from the snapshot `locate` took for the same query
    settings = cat.settings["site_location_checks"]
    roads_by = {r["project_name"]: sites.bounding_roads(r["bounding_roads"]) for r in rule_rows}
    outlines = {r["project_name"]: r["outline"] for r in rule_rows}
    query = site_location.roads_query(roads_by, outlines, settings)
    roads_path = None
    if query:
        pins = inputs.pinned(root, release)
        if pins is not None:
            roads_path = pins.get("osm_bounding_roads")
        else:
            row = osm.latest(root, release, site_location.ROADS_SNAPSHOT)
            roads_path = row["path"] if row and osm.query_of(root, row["path"]) == query else None
        if roads_path is None:
            d.checks.append(Check("site_location", "bounding roads snapshot", False,
                                  "no OSM roads snapshot for the keyed bounding_roads: run locate"))
            return out
        d.inputs["osm_bounding_roads"] = roads_path
    try:
        excepted = site_location.exceptions_of({r["project_name"]: r for r in rule_rows},
                                               roads_by)
    except sites.SiteFieldError as e:
        d.checks.append(Check("site_location", "road_check_exceptions", False, str(e)))
        return out
    for c in site_location.road_checks(root, roads_path, roads_by, outlines, settings, excepted):
        # an exception is reviewed by the user: it passes the run, and says so
        exc = c["ok"] == "exception"
        d.checks.append(Check("site_location", f"{c['project_name']}: {c['check']}", bool(c["ok"]),
                              ("exception: " if exc else "") + c["detail"]))
    return out


def build(root, release, cat, tables):
    """Derived tables for a release whose launch tables are built. Never raises for a data
    problem: each becomes a failed Check."""
    d = Derived()
    projects, flats = tables["projects"], tables["flat_types"]
    launch_date = tables["releases"][0]["launch_date"]

    try:
        rows, notes = resale_levels.compute(root, release, launch_date, projects, flats,
                                            cat.settings)
        d.tables["resale_levels"] = rows
        d.notes += notes
        d.inputs["resale_prices"] = rows[0]["source_ref"] if rows else ""
        d.checks.append(Check("resale_levels", "window complete and every pair built", True,
                              f"{len(rows)} project x flat type rows"))
    except (resale_levels.ResaleError, inputs.InputError, manifest.ManifestError) as e:
        d.checks.append(Check("resale_levels", "build", False, str(e)))

    try:
        sites_ = _sites(root, release, projects, cat, d)
        cfg = cat.settings["walk_to_mrt"]
        if sites_:
            net = walk_network.network_settings(cat.settings)
            outlines = {s["project_name"]: s["outline"] for s in sites_}
            path = walk_network.snapshot_path(root, release,
                                              walk_network.network_query(outlines, net))
            barrier_path = walk_network.barrier_snapshot_path(root, release, outlines, net)
            rows, detail = walk_network.compute(root, release, sites_, net, path, barrier_path,
                                                cfg["start"])
            d.inputs[walk_network.SNAPSHOT] = path
            d.inputs[walk_barriers.SNAPSHOT] = barrier_path
            # permanent check (user, 2026-11-09): no walk crosses an expressway or water
            # without a mapped bridge or underpass
            for w in detail:
                found = json.loads(w["barrier_crossings"])
                d.checks.append(Check(
                    "walk_to_mrt", f"{w['project_name']}: no unbridged crossing of an "
                    f"expressway or water", not found, "; ".join(
                        f"crosses {c['barrier']} ({c['barrier_id']}) on {c['on']} at "
                        f"{c['lat']},{c['lon']}" for c in found) or "none"))
                if w["start_note"]:
                    d.notes.append(f"walk_to_mrt {w['project_name']}: {w['start_note']}")
            d.tables["walk_to_mrt"], d.walk_detail = rows, detail
            d.inputs["mrt_station_exits"] = rows[0]["source_ref"].split("; ")[0]
            for w in detail:
                if w["start_gap_m"] > cfg["flag_start_gap_m"]:
                    d.notes.append(f"REVIEW walk_to_mrt {w['project_name']}: start gap "
                                   f"{w['start_gap_m']} m > {cfg['flag_start_gap_m']} m "
                                   f"({w['walk_minutes']} min, {w['walk_metres']} m to "
                                   f"{w['station_name']} {w['exit_code']}); figure unchanged")
            d.checks.append(Check("walk_to_mrt", "every located project routed", True,
                                  f"{len(rows)} walks from the {walk_to_mrt.STARTS[cfg['start']]}"))
    except (walk_to_mrt.WalkError, inputs.InputError, manifest.ManifestError,
            osm.OSMError) as e:
        d.checks.append(Check("walk_to_mrt", "build", False, f"{type(e).__name__}: {e}"))

    # the inputs actually used, with their checksums
    by_path = {r["path"]: r for r in manifest.read(root)}
    d.input_rows = [{"input": k.split(" ")[0], "path": p, "sha256": by_path[p]["sha256"]}
                    for k, p in sorted(d.inputs.items()) if p in by_path]
    return d
