"""Does a walk cross an expressway or water without a mapped bridge or underpass? (user,
2026-11-09: an acceptance criterion for the OSM walks.)

Barriers come from one Overpass snapshot per release, osm_walk_barriers (`walk-barriers
<release>`), of the ways and relations passing settings.yaml walk_to_mrt.osm_network.barriers
in the same padded site boxes as the walking network. A walk is a list of segments, each on an
OSM way of the network or a straight gap leg (way None). A segment crossing a barrier line is
fine only when the crossing is grade-separated as mapped: the walk's way or the barrier is a
bridge or tunnel (any value but "no"; a waterway in a culvert counts as a tunnel), the
barrier is underground, or their layers differ. Anything else is reported, never fixed.
"""
import math

from pipeline import geo
from pipeline.clients import osm
from pipeline.derived import walk_network
from pipeline.derived.walk_to_mrt import WalkError

SNAPSHOT = "osm_walk_barriers"


def barrier_filters(cfg):
    filters = cfg.get("barriers") or []
    if not filters or not all(str(f).startswith("[") for f in filters):
        raise WalkError("settings.yaml walk_to_mrt.osm_network.barriers must list Overpass tag "
                        "filters")
    return filters


def barrier_query(outlines, cfg):
    parts = "".join(f"{kind}{f}({osm.bbox_text(b)});"
                    for _, b in walk_network.boxes(outlines, cfg["snapshot_pad_m"])
                    for f in barrier_filters(cfg) for kind in ("way", "relation"))
    return f"[out:json][timeout:300];({parts});out geom;"


def fetch(root, release, refetch=False, reason="", say=print):
    """`walk-barriers <release>`: the release's barrier snapshot, as walk_network.fetch."""
    from pipeline.config import load_settings
    cfg = walk_network.network_settings(load_settings(root))
    outlines = walk_network.release_outlines(root, release)
    if not outlines:
        raise WalkError(f"{release}: no located site in site_locations.csv: run locate first")
    query = barrier_query(outlines, cfg)
    row = osm.latest(root, release, SNAPSHOT)
    if row and not refetch and osm.query_of(root, row["path"]) == query:
        say(f"walk-barriers {release}: using {row['path']} (same query)")
        return row["path"]
    note = ""
    if row:
        if not reason:
            raise WalkError(f"{release} already has {row['path']}: give --reason")
        note = f"supersedes {row['path']}: {reason}"
    row = osm.snapshot(root, release, SNAPSHOT, query, note=note)
    say(f"walk-barriers {release}: saved {row['path']} ({row['bytes']:,} bytes)")
    return row["path"]


def snapshot_path(root, release, outlines, cfg):
    row = osm.latest(root, release, SNAPSHOT)
    if row is None or osm.query_of(root, row["path"]) != barrier_query(outlines, cfg):
        raise WalkError(f"no {SNAPSHOT} snapshot of this query: run walk-barriers {release}")
    return row["path"]


def kind(tags):
    if tags.get("highway", "").startswith("motorway"):
        return f"expressway {tags.get('name', '')}".strip()
    if "waterway" in tags:
        return f"waterway={tags['waterway']} {tags.get('name', '')}".strip()
    return f"water {tags.get('name', '')}".strip()


def barrier_lines(data):
    """[(polyline [[lon, lat]], tags, element id)]: every way, and every member way of every
    relation (with the relation's tags; a member's own bridge/tunnel/layer tags are not in an
    `out geom` relation, so a relation member is never grade-separated here)."""
    out = []
    for e in data["elements"]:
        if e["type"] == "way":
            out.append(([[p["lon"], p["lat"]] for p in e["geometry"]], e.get("tags", {}),
                        f"way/{e['id']}"))
        elif e["type"] == "relation":
            for m in e.get("members", []):
                if m["type"] == "way" and m.get("geometry"):
                    out.append(([[p["lon"], p["lat"]] for p in m["geometry"] if p],
                                e.get("tags", {}), f"relation/{e['id']}"))
    return out


def _separated(tags):
    return (tags.get("bridge", "no") != "no" or tags.get("tunnel", "no") != "no"
            or tags.get("location") in ("underground", "underwater"))


def _layer(tags):
    try:
        return int(str(tags.get("layer", "0")).split(";")[0])
    except ValueError:
        return 0


def crossings(segments, lines, way_tags):
    """Every crossing of a walk's segments ([lon1, lat1, lon2, lat2, way id or None]) with a
    barrier line that isn't mapped as grade-separated: [{barrier, barrier_id, on, lat, lon}]."""
    if not segments:
        return []
    lat0 = math.radians(segments[0][1])
    xs = [c for s in segments for c in (s[0], s[2])]
    ys = [c for s in segments for c in (s[1], s[3])]
    lo_x, hi_x, lo_y, hi_y = min(xs) - .001, max(xs) + .001, min(ys) - .001, max(ys) + .001
    found = []
    for line, btags, bid in lines:
        # bounding boxes, not vertices: a long straight barrier can cross with both ends far off
        if (not line or max(x for x, _ in line) < lo_x or min(x for x, _ in line) > hi_x
                or max(y for _, y in line) < lo_y or min(y for _, y in line) > hi_y):
            continue
        bxy = [geo._xy(x, y, lat0) for x, y in line]
        for x1, y1, x2, y2, way in segments:
            a, b = geo._xy(x1, y1, lat0), geo._xy(x2, y2, lat0)
            wtags = way_tags.get(way, {}) if way is not None else {}
            for c, d in zip(bxy, bxy[1:]):
                if not geo._segments_cross(a, b, c, d):
                    continue
                if _separated(btags) or (way is not None and (
                        _separated(wtags) or _layer(wtags) != _layer(btags))):
                    continue
                # where along ab it crosses cd
                den = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0])
                t = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / den
                found.append({"barrier": kind(btags), "barrier_id": bid,
                              "on": f"way/{way}" if way is not None else "straight gap leg",
                              "lat": round(y1 + t * (y2 - y1), 6),
                              "lon": round(x1 + t * (x2 - x1), 6)})
    return found


def way_tags(data):
    return {e["id"]: e.get("tags", {}) for e in data["elements"] if e["type"] == "way"}
