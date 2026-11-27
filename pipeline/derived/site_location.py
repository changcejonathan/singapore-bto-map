"""python -m pipeline locate <release>: propose each project's site point and outline.

Point, rule v3 (user, 2026-11-09; OneMap's terms bar publishing its data; every release from
osm-walks step 6): from the OSM outline alone. The point is the area-weighted centre of the
project's OSM outline (location_method osm_outline_centroid); where a concave outline puts
that outside, the point inside the outline farthest from its edges (osm_outline_inside_point;
geo.inside_point, to within settings.yaml site_point_rule.inside_point_tolerance_m). A project
with no OSM outline stops locate: no point is invented. The rule is recorded in the notes and
start_point_basis. Rules v1 and v2 (OneMap's block points) were removed with the OneMap client
in osm-walks step 5.

Outline (block 5 spec): the OSM way or multipolygon relation tagged landuse=construction
whose name equals the project name exactly, anywhere in Singapore, from one Overpass query
per release saved as a raw snapshot (pipeline/clients/osm.py). Zero matches stop. Same-name
outlines: the osm_id already set in site_locations.csv (a choice made by hand) is kept;
otherwise the one candidate that every keyed bounding road comes within bounding_road_max_m
of; otherwise locate stops for a choice by hand. There is no substitute shape. A relation with
several outer rings is a MultiPolygon (user, block 5), and a point inside any ring passes.

Checks per project: the site point is inside the outline; every road in bounding_roads (keyed
from the site plan) comes within settings.yaml site_location_checks.bounding_road_max_m of
the outline's edge, measured against the OSM highway ways of that exact name, from a second
snapshot. The distance is reported for every road. A release with no bounding_roads keyed
reports the road check as "not run (none keyed)".

Output: data/interim/<release>/site_location_proposed.csv and site_location_checks.csv, always.
data/curated/site_locations.csv is updated only when every check passes: lat, lon,
location_method, osm_id, outline_method and osm_snapshot of unconfirmed rows, and new rows for
projects that have none. notes starts with "Point: <how it was found>.", replaced in place on
each run; notes keyed by hand follow it after "; " and are never changed. confirmed_by and
confirmed_on are never written. A road listed in road_check_exceptions (user-reviewed) is
reported as "exception", not "pass", and doesn't stop the write. A confirmed row, or one whose
location_method is manual, is never changed; a proposal that differs from it is reported.
"""
import json
import re

from pipeline import geo, sites
from pipeline.clients import osm
from pipeline.config import load_settings
from pipeline.sources import read_csv, write_csv

CENTROID = "osm_outline_centroid"
INSIDE = "osm_outline_inside_point"
V3_METHODS = (CENTROID, INSIDE)
RULE_V3 = "v3"
OUTLINE_SNAPSHOT = "osm_site_outlines"
ROADS_SNAPSHOT = "osm_bounding_roads"
# the bounding roads around every same-name candidate outline, taken to choose between them
# (a separate name: osm_bounding_roads stays the chosen outlines' query)
CANDIDATE_ROADS_SNAPSHOT = "osm_bounding_roads_candidates"
PROPOSED_COLUMNS = ["project_id", "project_name", "lat", "lon", "location_method", "point_case",
                    "osm_id", "outline_method", "osm_snapshot", "area_ha", "outline"]
POINT_NOTE = "Point: "
CHECK_COLUMNS = ["project_name", "check", "ok", "detail", "distance_m"]


class LocateError(Exception):
    pass


def curated_path(root):
    return root / "data" / "curated" / "site_locations.csv"


def roster(root, release):
    path = root / "data" / "processed" / release / "projects.csv"
    if not path.exists():
        raise LocateError(f"{path.relative_to(root).as_posix()} missing: run the release first")
    return read_csv(path)[1]


def point_rule(settings, release):
    """'v3', the only rule (settings.yaml site_point_rule.default; recorded in the freeze
    notes). Any other value, or a per-release override, is an error."""
    cfg = settings.get("site_point_rule") or {}
    rule = (cfg.get("releases") or {}).get(release, cfg.get("default"))
    if rule != RULE_V3:
        raise LocateError(f"settings.yaml site_point_rule for {release}: {rule!r}; only "
                          f"{RULE_V3!r} is supported (rules v1 and v2 were removed with OneMap)")
    return rule


def inside_tolerance(settings):
    """settings.yaml site_point_rule.inside_point_tolerance_m, required."""
    tol = (settings.get("site_point_rule") or {}).get("inside_point_tolerance_m")
    if not isinstance(tol, (int, float)) or isinstance(tol, bool) or tol <= 0:
        raise LocateError("settings.yaml site_point_rule.inside_point_tolerance_m must be a "
                          f"positive number of metres for rule v3 (is {tol!r})")
    return tol


def centroid_point(shape):
    """(lat, lon) of the outline's area-weighted centroid, rounded to 6 dp."""
    lon, lat = geo.centroid(shape)
    return round(lat, 6), round(lon, 6)


def v3_point(shape, osm_id, tolerance_m):
    """(lat, lon, location_method, case) under rule v3 (user, 2026-11-09): taken from the OSM
    outline alone. The outline's area-weighted centre (osm_outline_centroid); where a concave
    outline puts that outside, the point inside it farthest from its edges
    (osm_outline_inside_point, to within tolerance_m). Rounded to 6 dp."""
    lat, lon = centroid_point(shape)
    if geo.contains(shape, lon, lat):
        return lat, lon, CENTROID, f"v3: area-weighted centre of OSM outline {osm_id}"
    x, y = geo.inside_point(shape, tolerance_m)
    lat, lon = round(y, 6), round(x, 6)
    if not geo.contains(shape, lon, lat):
        raise LocateError(f"OSM outline {osm_id}: the inside point {lat},{lon} falls outside "
                          f"once rounded to 6 dp")
    return lat, lon, INSIDE, (f"v3: point inside OSM outline {osm_id} farthest from its edges, "
                              f"as its area-weighted centre falls outside")


# The point note is "Point: <case>." and ends at the first "." followed by the end, a space
# or ";" — so a case may hold neither ". " nor ";" (point_note() refuses one). Notes keyed by
# hand are appended after it with "; " (user, 2026-11-07) and never rewritten.
POINT_RE = re.compile(r"Point: .*?\.(?=$|[ ;])")
HAND_SEPARATOR = "; "


def point_note(case):
    note = f"{POINT_NOTE}{case}."
    if ". " in case or ";" in case or POINT_RE.fullmatch(note) is None:
        raise LocateError(f"point note {note!r} can't be told apart from hand notes")
    return note


def split_notes(notes):
    """(point note or '', everything else verbatim with the point note cut out)."""
    m = POINT_RE.search(notes or "")
    if m is None:
        return "", notes or ""
    rest = notes[:m.start()] + notes[m.end():]
    return m.group(0), rest.strip().removeprefix(HAND_SEPARATOR.strip()).strip()


def with_point_note(notes, case):
    """The point note replaced in place, or put first with any existing notes after it
    ("; "). Text outside the point note is kept as it is."""
    new = point_note(case)
    m = POINT_RE.search(notes or "")
    if m is not None:
        return notes[:m.start()] + new + notes[m.end():]
    return new + (HAND_SEPARATOR + notes if notes else "")


def _snapshot_for(root, release, name, query, refetch, say):
    """The latest snapshot whose saved query equals `query`, else a new one."""
    row = osm.latest(root, release, name)
    if row and not refetch and osm.query_of(root, row["path"]) == query:
        say(f"  using {row['path']}")
        return row["path"]
    row = osm.snapshot(root, release, name, query)
    say(f"  saved {row['path']}")
    return row["path"]


def outline_hits(data, name):
    """The landuse=construction elements named exactly `name`."""
    return [e for e in data["elements"] if e.get("tags", {}).get("name") == name
            and e.get("tags", {}).get("landuse") == "construction"]


def element_id(e):
    return f"{e['type']}/{e['id']}"


def match_outlines(data, names, keyed_ids=None):
    """({name: element}, {name: [ids]} for names that stop, {name: how it was chosen}).

    One element with the exact name is taken. With several, the one whose id is keyed in
    site_locations.csv (keyed_ids: {name: osm_id}), i.e. chosen by hand. Any other case stops
    the name (locate then tries the bounding roads)."""
    found, problems, chosen = {}, {}, {}
    for n in names:
        hits = outline_hits(data, n)
        ids = [element_id(e) for e in hits]
        if len(hits) == 1:
            found[n] = hits[0]
            continue
        keyed = (keyed_ids or {}).get(n)
        if len(hits) > 1 and keyed in ids:
            found[n] = hits[ids.index(keyed)]
            chosen[n] = (f"chosen from {len(hits)} same-name outlines {ids}: {keyed}, the "
                         f"osm_id set in site_locations.csv")
            continue
        problems[n] = ids
    return found, problems, chosen


def road_lines(data, road):
    return [[[p["lon"], p["lat"]] for p in e["geometry"]] for e in data["elements"]
            if e["type"] == "way" and e.get("tags", {}).get("name") == road]


def roads_query(roads_by, outlines, settings):
    """The Overpass query for every keyed road around its project's outline, or None."""
    wanted = [(road, geo.bbox(outlines[n], settings["road_search_pad_m"]))
              for n, roads in roads_by.items() for road in roads]
    return osm.roads_query(wanted) if wanted else None


NOT_FOUND, TOO_FAR = "road not found in OSM", "road too far"


def road_checks(root, roads_path, roads_by, outlines, settings, exceptions_by=None):
    """One check row per keyed road, or 'not run (none keyed)'. A failure says which kind:
    'road not found in OSM' (no highway of that exact name near the outline) or 'road too far'
    (distance reported). A failing road listed in road_check_exceptions (user-reviewed) is
    reported as ok 'exception' with the user's reason, never as a pass."""
    checks = []
    exceptions_by = exceptions_by or {}
    data = osm.load(root, roads_path) if roads_path else None
    limit, pad = settings["bounding_road_max_m"], settings["road_search_pad_m"]
    for n, roads in roads_by.items():
        if not roads:
            checks.append({"project_name": n, "check": "bounding roads along outline",
                           "ok": True, "detail": "not run (none keyed)", "distance_m": ""})
        excepted = exceptions_by.get(n, {})
        for road in roads:
            box = geo.bbox(outlines[n], pad)
            lines = [ln for ln in road_lines(data, road)
                     if any(box[0] <= y <= box[2] and box[1] <= x <= box[3] for x, y in ln)]
            if not lines:
                ok, d_text = False, ""
                detail = (f"{NOT_FOUND}: no OSM highway named {road!r} within {pad} m of the "
                          f"outline ({roads_path})")
            else:
                d = geo.line_to_boundary_m(outlines[n], lines)
                ok, d_text = d <= limit, f"{d:.1f}"
                detail = (("" if ok else f"{TOO_FAR}: ") + f"{d:.1f} m from the outline edge "
                          f"(limit {limit} m; {len(lines)} OSM ways)")
            if road in excepted:
                if ok:
                    detail += f"; road_check_exceptions has an entry, not needed: {excepted[road]}"
                else:
                    ok, detail = "exception", f"{detail}; reviewed by user: {excepted[road]}"
            checks.append({"project_name": n, "check": f"bounding road {road}", "ok": ok,
                           "detail": detail, "distance_m": d_text})
    return checks


def pick_by_roads(root, roads_path, candidates, roads_by, settings):
    """Same-name outlines not chosen by hand (user, 2026-11-09): ({name: element},
    {name: how}, {name: [problem]}). The candidate that every keyed bounding road comes within
    bounding_road_max_m of is taken, if exactly one does; otherwise the name stops, and the
    choice is made by hand (osm_id in site_locations.csv)."""
    found, chosen, problems = {}, {}, {}
    for n, els in candidates.items():
        ids = [element_id(e) for e in els]
        roads = roads_by.get(n) or []
        if not roads:
            problems[n] = ids + ["no bounding_roads keyed to choose by; set osm_id in "
                                 "site_locations.csv to choose"]
            continue
        passing = [e for e in els if all(
            c["ok"] is True for c in road_checks(root, roads_path, {n: roads},
                                                 {n: osm.element_geometry(e)}, settings))]
        if len(passing) == 1:
            found[n] = passing[0]
            chosen[n] = (f"chosen from {len(els)} same-name outlines {ids}: the only one all "
                         f"{len(roads)} bounding roads come within "
                         f"{settings['bounding_road_max_m']} m of")
        else:
            problems[n] = ids + [f"{len(passing)} pass the bounding-road check; set osm_id in "
                                 f"site_locations.csv to choose"]
    return found, chosen, problems


def ok_text(ok):
    return "exception" if ok == "exception" else ("pass" if ok else "FAIL")


def exceptions_of(rows_by_name, roads_by):
    """{project: {road: reason}} from site_locations rows, checked against their roads."""
    return {n: sites.road_check_exceptions(rows_by_name.get(n, {}).get("road_check_exceptions", ""),
                                           roads) for n, roads in roads_by.items()}


def locate(root, release, refetch=False, say=print):
    """Returns 0 when every project was located, every check passed and site_locations.csv
    was updated; 1 when a check failed (nothing written) or some project has no point (the
    others written, that one left blank; user, 2026-11-06)."""
    all_settings = load_settings(root)
    settings = all_settings["site_location_checks"]
    rule = point_rule(all_settings, release)
    tolerance = inside_tolerance(all_settings)
    projects = roster(root, release)
    names = [p["project_name"] for p in projects]
    cols, curated = read_csv(curated_path(root))
    keyed = {r["project_name"]: r for r in curated if r["release"] == release}
    stray = sorted(set(keyed) - set(names))
    if stray:
        raise LocateError(f"site_locations.csv names not in the {release} roster: {stray}")
    say(f"  point rule {rule}")
    no_point, errors = {}, []

    # outlines
    say("  OSM outlines:")
    outline_path = _snapshot_for(root, release, OUTLINE_SNAPSHOT, osm.outline_query(names),
                                 refetch, say)
    outline_data = osm.load(root, outline_path)
    keyed_ids = {n: r["osm_id"] for n, r in keyed.items() if r["osm_id"]}
    found, missing, chosen = match_outlines(outline_data, names, keyed_ids)
    # same-name outlines not chosen by hand: the bounding roads decide, if they can
    ambiguous = {n: outline_hits(outline_data, n) for n in missing
                 if len(outline_hits(outline_data, n)) > 1}
    amb_roads = {n: sites.bounding_roads(keyed.get(n, {}).get("bounding_roads", ""))
                 for n in ambiguous}
    wanted = [(road, geo.bbox(osm.element_geometry(e), settings["road_search_pad_m"]))
              for n, els in ambiguous.items() for e in els for road in amb_roads[n]]
    amb_path = None
    if wanted:
        say("  OSM bounding roads, to choose between same-name outlines:")
        amb_path = _snapshot_for(root, release, CANDIDATE_ROADS_SNAPSHOT,
                                 osm.roads_query(wanted), refetch, say)
    f2, c2, p2 = pick_by_roads(root, amb_path, ambiguous, amb_roads, settings)
    found.update(f2)
    chosen.update(c2)
    for n in f2:
        missing.pop(n)
    missing.update(p2)
    for n, ids in missing.items():
        els = [i for i in ids if "/" in i]
        if not ids:
            # no outline: no point is invented (user, 2026-11-09)
            errors.append(f"{n}: no OSM outline: no landuse=construction way or relation "
                          f"named exactly {n!r} in {outline_path}; stopped, no point is "
                          f"invented")
        else:
            errors.append(f"{n}: {len(els)} OSM landuse=construction elements named exactly "
                          f"{n!r} {ids}")
    if errors:
        raise LocateError("stopped, nothing written:\n  " + "\n  ".join(errors))

    proposed, checks = [], []
    outlines = {}
    for n, how in chosen.items():
        checks.append({"project_name": n, "check": "outline chosen among same-name outlines",
                       "ok": True, "detail": how, "distance_m": ""})
    for p in projects:
        n = p["project_name"]
        el = found[n]
        osm_id = f"{el['type']}/{el['id']}"
        shape = osm.element_geometry(el)
        outlines[n] = shape
        try:
            lat, lon, method, case = v3_point(shape, osm_id, tolerance)
        except LocateError as e:
            no_point[n] = str(e)
            continue
        inside = geo.contains(shape, lon, lat)
        checks.append({"project_name": n, "check": "site point inside outline", "ok": inside,
                       "detail": f"{lat},{lon} in {osm_id}", "distance_m": ""})
        area = sum(geo.area_m2(poly[0][:-1]) - sum(geo.area_m2(h[:-1]) for h in poly[1:])
                   for poly in geo.polygons(shape))
        proposed.append({
            "project_id": p["project_id"], "project_name": n, "lat": lat, "lon": lon,
            "location_method": method, "point_case": case, "osm_id": osm_id,
            "outline_method": "osm_way" if el["type"] == "way" else "osm_relation",
            "osm_snapshot": outline_path, "area_ha": round(area / 10000, 2),
            "outline": shape})

    # bounding roads
    roads_by = {n: sites.bounding_roads(keyed.get(n, {}).get("bounding_roads", ""))
                for n in names if n in outlines}
    query = roads_query(roads_by, outlines, settings)
    roads_path = None
    if query:
        say("  OSM bounding roads:")
        roads_path = _snapshot_for(root, release, ROADS_SNAPSHOT, query, refetch, say)
    try:
        excepted = exceptions_of(keyed, roads_by)
    except sites.SiteFieldError as e:
        raise LocateError(f"stopped, nothing written: {e}")
    checks += road_checks(root, roads_path, roads_by, outlines, settings, excepted)

    out = root / "data" / "interim" / release
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "site_location_proposed.csv", PROPOSED_COLUMNS,
              [{**r, "outline": json.dumps(r["outline"], separators=(",", ":"))} for r in proposed])
    write_csv(out / "site_location_checks.csv", CHECK_COLUMNS,
              [{**c, "ok": ok_text(c["ok"])} for c in checks])
    for c in checks:
        say(f"  {ok_text(c['ok'])}  {c['project_name']}: {c['check']}: {c['detail']}")
    for n, why in no_point.items():
        say(f"  BLANK {n}: no point ({why})")
    failed = [c for c in checks if not c["ok"]]
    if failed:
        say(f"locate {release}: {len(failed)} check(s) failed; site_locations.csv not changed. "
            f"Review on the check map.")
        return 1

    # update the curated file
    fields = ["lat", "lon", "location_method", "osm_id", "outline_method", "osm_snapshot"]
    kept = []
    for r in proposed:
        n = r["project_name"]
        row = keyed.get(n)
        if row is None:
            row = {c: "" for c in cols}
            row.update(release=release, project_name=n)
            curated.append(row)
        if row["confirmed_by"] or row["location_method"] == "manual":
            diff = [f for f in fields if str(row[f]) != str(r[f])]
            if diff:
                kept.append(f"{n}: kept ({'confirmed' if row['confirmed_by'] else 'manual'}); "
                            f"proposal differs in {diff}")
            elif row["location_method"] != "manual":
                # same values: only the point note is brought up to date (e.g. the rule
                # version, user 2026-11-07); the confirmed values are untouched
                new = with_point_note(row["notes"], r["point_case"])
                if new != row["notes"]:
                    row["notes"] = new
                    kept.append(f"{n}: confirmed values unchanged; point note updated")
            continue
        row.update({f: r[f] for f in fields})
        # how the point was found, after any note keyed by hand
        row["notes"] = with_point_note(row["notes"], r["point_case"])
    for n, why in no_point.items():
        row = keyed.get(n)
        if row is None or row["confirmed_by"] or row["location_method"] == "manual":
            continue
        row.update({f: "" for f in fields})
        row["notes"] = with_point_note(row["notes"], f"none ({why})")
    write_csv(curated_path(root), cols, curated)
    for k in kept:
        say(f"  note  {k}")
    blank = f"; {len(no_point)} left blank: {sorted(no_point)}" if no_point else ""
    say(f"locate {release}: {len(proposed)} of {len(names)} proposed values written to "
        f"data/curated/site_locations.csv{blank} (confirmed_by / confirmed_on left for you)")
    return 1 if no_point else 0
