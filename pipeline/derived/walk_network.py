"""Walking time from each site to its nearest MRT station exit over an OpenStreetMap walking
network (OSM pivot step 2, user 2026-11-09; replaced the OneMap routes, whose terms bar
publishing them, for every release from osm-walks step 6).

- Network: one Overpass snapshot per release (`walk-network <release>`), named
  osm_walk_network: every way passing settings.yaml walk_to_mrt.osm_network.way_filter (OSMnx's
  published "walk" filter, copied with its version cited) or one of its extra_way_filters
  (cycleways open to people on foot: Singapore's park connectors, user 2026-11-09) in each
  site's outline box padded by snapshot_pad_m, as one union query. A snapshot that replaces an
  earlier one of the release says so in its manifest notes ("supersedes <path>: <reason>");
  the manifest is append-only, so the earlier rows stay as they were. `run` reads only the snapshot, never the live API; a
  frozen release reads the one its inputs.csv pins.
- Graph, per site: the snapshot's ways with a vertex in that site's padded box, one edge per
  pair of consecutive vertices, weighted by its straight length, walkable both ways; then
  only the largest connected piece (OSMnx's default, retain_all=False), so a start or exit
  can't snap onto an isolated scrap of path.
- Start and each exit snap to the nearest point on the nearest edge, except that the start
  snaps to the nearest edge its straight start leg reaches without crossing a barrier
  (walk_barriers.py: an expressway or water, unless the barrier is mapped as a bridge or
  tunnel) (user, 2026-11-09, for every site: a stream runs through Chencharu Acres and its
  nearest path is across it). Where that skips a nearer path, detail start_note says which
  and why. One shortest-path search
  per site (networkx Dijkstra from the snapped start) gives the network distance to every
  snapped exit; the straight gaps are added back:
    walk_metres  = start_gap_m + network_metres + end_gap_m
    walk_seconds = walk_metres * 60 / metres_per_minute
    walk_minutes = walk_seconds / 60, rounded to the nearest whole minute
- Candidates: the MRT exits (walk_to_mrt.load_exits) inside the site's padded box. The
  shortest walk wins; ties go to station name, then exit code.
- Guards (a failure is an error, never a silent result): the winning route stays at least
  edge_guard_m inside the padded box, and its walk is shorter than the straight line from the
  start to the box edge, so no exit or path outside the snapshot could beat it.
- Crossings: every walk is checked for crossing a barrier without a mapped bridge or
  underpass (detail barrier_crossings; `run` fails the walk's check if any), over the
  release's osm_walk_barriers snapshot, pinned like the network. Detail road_crossings lists
  the mapped crossing ways the walk uses (crossing=*, or footway/cycleway=crossing), for review
  on the check map.
"""
import json
import math

import networkx as nx
import numpy as np

from pipeline import geo
from pipeline.clients import osm
from pipeline.derived import inputs, walk_to_mrt
from pipeline.derived.walk_to_mrt import STARTS, WalkError
from pipeline.sources import read_csv

SNAPSHOT = "osm_walk_network"
DETAIL_COLUMNS = ["project_id", "project_name", "start", "station_name", "exit_code",
                  "walk_minutes", "walk_metres", "walk_seconds", "network_metres",
                  "start_gap_m", "end_gap_m", "straight_line_m", "exits_considered",
                  "start_lat", "start_lon", "start_note", "barrier_crossings", "road_crossings",
                  "route"]
ROUTE_SOURCE = "OpenStreetMap walking network, shortest path; start and end gaps added back"



def network_settings(settings):
    """walk_to_mrt.osm_network, checked: positive numbers and a way filter."""
    cfg = settings["walk_to_mrt"].get("osm_network") or {}
    for k in ("snapshot_pad_m", "edge_guard_m", "metres_per_minute"):
        v = cfg.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
            raise WalkError(f"settings.yaml walk_to_mrt.osm_network.{k} must be a positive "
                            f"number, got {v!r}")
    if cfg["edge_guard_m"] >= cfg["snapshot_pad_m"]:
        raise WalkError("settings.yaml walk_to_mrt.osm_network: edge_guard_m must be below "
                        "snapshot_pad_m")
    filters = [cfg.get("way_filter", "")] + list(cfg.get("extra_way_filters") or [])
    if not all(str(f).startswith('["highway"') for f in filters):
        raise WalkError("settings.yaml walk_to_mrt.osm_network: way_filter and each of "
                        'extra_way_filters must start with ["highway"')
    return cfg


def boxes(outlines, pad_m):
    """[(project_name, padded box)] in project-name order: the query and the graphs use the
    same boxes."""
    return [(n, geo.bbox(outlines[n], pad_m)) for n in sorted(outlines)]


def network_query(outlines, cfg):
    """The Overpass query: every way passing the walk filter or an extra filter in any site's
    padded box."""
    filters = [cfg["way_filter"]] + list(cfg.get("extra_way_filters") or [])
    parts = "".join(f"way{f}({osm.bbox_text(b)});"
                    for _, b in boxes(outlines, cfg["snapshot_pad_m"]) for f in filters)
    return f"[out:json][timeout:300];({parts});out geom;"


def release_outlines(root, release):
    """{project_name: outline} of the release's located site_locations rows, each from the
    snapshot and osm_id its row pins."""
    from pipeline.derived import site_location
    rows = [r for r in read_csv(site_location.curated_path(root))[1]
            if r["release"] == release and r["lat"] and r["osm_snapshot"] and r["osm_id"]]
    loaded, out = {}, {}
    for r in rows:
        snap = r["osm_snapshot"]
        loaded.setdefault(snap, osm.load(root, snap))
        el = next((e for e in loaded[snap]["elements"]
                   if f"{e['type']}/{e['id']}" == r["osm_id"]), None)
        if el is None:
            raise WalkError(f"{r['project_name']}: {r['osm_id']} not in {snap}")
        out[r["project_name"]] = osm.element_geometry(el)
    return out


def fetch(root, release, refetch=False, reason="", say=print):
    """`walk-network <release>`: the release's walking-network snapshot. An existing snapshot
    of the same query is reused unless refetch. A new snapshot replacing an earlier one needs
    `reason`, recorded in its manifest notes with the path it supersedes. Returns its path."""
    from pipeline.config import load_settings
    cfg = network_settings(load_settings(root))
    outlines = release_outlines(root, release)
    if not outlines:
        raise WalkError(f"{release}: no located site in site_locations.csv: run locate first")
    query = network_query(outlines, cfg)
    row = osm.latest(root, release, SNAPSHOT)
    if row and not refetch and osm.query_of(root, row["path"]) == query:
        say(f"walk-network {release}: using {row['path']} (same query; --refetch for a new one)")
        return row["path"]
    note = ""
    if row:
        if not reason:
            raise WalkError(f"{release} already has {row['path']}: give --reason for the new "
                            f"snapshot that supersedes it")
        note = f"supersedes {row['path']}: {reason}"
    say(f"walk-network {release}: asking Overpass for {len(outlines)} site boxes padded by "
        f"{cfg['snapshot_pad_m']} m")
    row = osm.snapshot(root, release, SNAPSHOT, query, note=note)
    data = osm.load(root, row["path"])
    ways = sum(1 for e in data["elements"] if e["type"] == "way")
    say(f"  saved {row['path']} ({row['bytes']:,} bytes, {ways:,} ways)")
    return row["path"]


def snapshot_path(root, release, query):
    """The snapshot `run` reads: the frozen pin, else the latest whose query equals `query`."""
    pins = inputs.pinned(root, release)
    if pins is not None:
        if SNAPSHOT not in pins:
            raise WalkError(f"{release} is frozen but inputs.csv pins no {SNAPSHOT}")
        return pins[SNAPSHOT]
    row = osm.latest(root, release, SNAPSHOT)
    if row is None or osm.query_of(root, row["path"]) != query:
        raise WalkError(f"no {SNAPSHOT} snapshot for this release's sites and settings: "
                        f"run walk-network {release}")
    return row["path"]


# ------------------------------------------------------------------ the graph and the walk

def _in_box(lat, lon, box):
    return box[0] <= lat <= box[2] and box[1] <= lon <= box[3]


def site_graph(data, box):
    """The largest connected piece of the walking graph of the ways with a vertex in `box`.
    Nodes are OSM node ids with lon / lat; edges carry `weight` in metres."""
    g = nx.Graph()
    for e in data["elements"]:
        if e["type"] != "way":
            continue
        if len(e.get("nodes", [])) != len(e.get("geometry", [])):
            raise WalkError(f"way {e['id']}: node ids and geometry don't line up")
        pts = e["geometry"]
        if not any(_in_box(p["lat"], p["lon"], box) for p in pts):
            continue
        for (a, pa), (b, pb) in zip(zip(e["nodes"], pts), zip(e["nodes"][1:], pts[1:])):
            if a == b:
                continue
            length = geo.straight_m(pa["lat"], pa["lon"], pb["lat"], pb["lon"])
            if g.has_edge(a, b) and g[a][b]["weight"] <= length:
                continue
            g.add_edge(a, b, weight=length, way=e["id"])
            g.nodes[a]["lon"], g.nodes[a]["lat"] = pa["lon"], pa["lat"]
            g.nodes[b]["lon"], g.nodes[b]["lat"] = pb["lon"], pb["lat"]
    if g.number_of_edges() == 0:
        raise WalkError("no walkable way in the box")
    piece = max(nx.connected_components(g), key=lambda c: (len(c), -min(c)))
    return g.subgraph(piece).copy()


class Snapper:
    """Nearest point on the nearest edge of a graph, in a local metric projection."""

    def __init__(self, g, lat0):
        self.lat0 = math.radians(lat0)
        self.edges = list(g.edges())
        xy = lambda n: geo._xy(g.nodes[n]["lon"], g.nodes[n]["lat"], self.lat0)
        self.a = np.array([xy(u) for u, _ in self.edges])
        self.b = np.array([xy(v) for _, v in self.edges])
        self.g = g

    def snap(self, lat, lon, ok=None):
        """(u, v, t, (lon, lat) of the snapped point, gap in metres, [skipped]): the point is
        u + t(v - u), on the nearest edge, or with `ok` the nearest edge whose snapped point
        passes ok(at). `skipped` lists the nearer (u, v, at, gap) that didn't."""
        p = np.array(geo._xy(lon, lat, self.lat0))
        d = self.b - self.a
        l2 = (d * d).sum(axis=1)
        t = np.where(l2 > 0, ((p - self.a) * d).sum(axis=1) / np.where(l2 > 0, l2, 1), 0.0)
        t = np.clip(t, 0.0, 1.0)
        dist = np.hypot(*(self.a + t[:, None] * d - p).T)
        skipped = []
        for i in np.argsort(dist, kind="stable") if ok else [int(np.argmin(dist))]:
            u, v = self.edges[i]
            nu, nv = self.g.nodes[u], self.g.nodes[v]
            ti = float(t[i])
            at = (round(nu["lon"] + ti * (nv["lon"] - nu["lon"]), 7),
                  round(nu["lat"] + ti * (nv["lat"] - nu["lat"]), 7))
            gap = geo.straight_m(lat, lon, at[1], at[0])
            if ok is None or ok(at):
                return u, v, ti, at, gap, skipped
            skipped.append((u, v, at, gap))
        raise WalkError("no path reachable without crossing a barrier")


def _box_margin_m(lat, lon, box):
    """Straight distance from (lat, lon) inside `box` to its nearest side."""
    s, w, n, e = box
    return min(geo.straight_m(lat, lon, s, lon), geo.straight_m(lat, lon, n, lon),
               geo.straight_m(lat, lon, lat, w), geo.straight_m(lat, lon, lat, e))


def is_crossing(tags):
    """A way mapped as a crossing of a road: crossing=*, or footway/cycleway=crossing."""
    return "crossing" in tags or "crossing" in (tags.get("footway"), tags.get("cycleway"))


def nearest_walk(data, s_lat, s_lon, box, exits, cfg, barriers=None, tags=None):
    """The shortest walk from (s_lat, s_lon) to any exit inside `box`, over the snapshot.
    barriers: walk_barriers.barrier_lines of the release's barrier snapshot, or None (no start
    rule, no crossing check). tags: {way id: tags} of `data` (computed when None)."""
    from pipeline.derived import walk_barriers
    tags = walk_barriers.way_tags(data) if tags is None else tags
    g = site_graph(data, box)
    snapper = Snapper(g, s_lat)
    clear = None if barriers is None else (lambda at: not walk_barriers.crossings(
        [[s_lon, s_lat, at[0], at[1], None]], barriers, tags))
    su, sv, st, s_at, s_gap, skipped = snapper.snap(s_lat, s_lon, clear)
    start_note = ""
    if skipped:
        u, v, at, gap = skipped[0]
        why = walk_barriers.crossings([[s_lon, s_lat, at[0], at[1], None]], barriers, tags)[0]
        start_note = (f"nearest path way/{g[u][v]['way']}, {gap:.0f} m away, is across "
                      f"{why['barrier']} ({why['barrier_id']}) with no bridge or underpass "
                      f"mapped; the start leg goes to way/{g[su][sv]['way']}, {s_gap:.0f} m "
                      f"away, instead")
    weight, s_way = g[su][sv]["weight"], g[su][sv]["way"]
    g.add_edge("start", su, weight=st * weight, way=s_way)
    g.add_edge("start", sv, weight=(1 - st) * weight, way=s_way)
    dist = nx.single_source_dijkstra_path_length(g, "start", weight="weight")
    cands = [ex for ex in exits if _in_box(ex["lat"], ex["lon"], box)]
    if not cands:
        raise WalkError("no MRT exit inside the snapshot box")
    best = None
    for ex in cands:
        u, v, t, at, e_gap, _ = snapper.snap(ex["lat"], ex["lon"])
        w = g[u][v]["weight"]
        ways = [(dist[u] + t * w, u), (dist[v] + (1 - t) * w, v)]
        if {u, v} == {su, sv}:   # same edge as the start: straight along it (wins a tie)
            ways.insert(0, (abs((st if u == su else 1 - st) - t) * w, "start"))
        net, via = min(ways, key=lambda x: x[0])
        total = s_gap + net + e_gap
        key = (total, ex["station"], ex["exit"])
        if best is None or key < best["key"]:
            best = {"key": key, "ex": ex, "net": net, "via": via, "at": at, "e_gap": e_gap,
                    "way": g[u][v]["way"]}
    full = ["start"] if best["via"] == "start" else nx.dijkstra_path(g, "start", best["via"],
                                                                     weight="weight")
    path = full[1:]
    ex = best["ex"]
    # each straight piece of the walk and the OSM way it runs on (None: a gap leg)
    where = lambda n: list(s_at) if n == "start" else [g.nodes[n]["lon"], g.nodes[n]["lat"]]
    segments = ([[s_lon, s_lat, *s_at, None]]
                + [[*where(a), *where(b), g[a][b]["way"]] for a, b in zip(full, full[1:])]
                + [[*where(full[-1]), *best["at"], best["way"]],
                   [*best["at"], ex["lon"], ex["lat"], None]])
    pts = ([[s_lon, s_lat], list(s_at)]
           + [[g.nodes[n]["lon"], g.nodes[n]["lat"]] for n in path]
           + [list(best["at"]), [ex["lon"], ex["lat"]]])
    # a snapped point on a node repeats it: drop repeats inside the route, keeping both ends
    line = pts[:1] + [p for i, p in enumerate(pts[1:-1], 1) if p != pts[i - 1]] + pts[-1:]
    total = best["key"][0]
    near = min(_box_margin_m(lat, lon, box) for lon, lat in line)
    if near < cfg["edge_guard_m"]:
        raise WalkError(f"route to {ex['station']} {ex['exit']} comes within {near:.0f} m of "
                        f"the snapshot's edge (guard {cfg['edge_guard_m']} m): widen "
                        f"snapshot_pad_m")
    reach = _box_margin_m(s_lat, s_lon, box)
    if total >= reach:
        raise WalkError(f"walk of {total:.0f} m is not shorter than the {reach:.0f} m from the "
                        f"start to the snapshot's edge: a nearer exit could lie outside it")
    seconds = round(total * 60 / cfg["metres_per_minute"])
    used, seen = [], set()
    for s in segments:
        t = tags.get(s[4], {}) if s[4] is not None else {}
        if is_crossing(t) and s[4] not in seen:
            seen.add(s[4])
            used.append({"way": f"way/{s[4]}", "crossing": t.get("crossing", "") or t.get(
                "footway", "") or t.get("cycleway", ""), "highway": t.get("highway", ""),
                "lat": round((s[1] + s[3]) / 2, 6), "lon": round((s[0] + s[2]) / 2, 6)})
    return {"station": ex["station"], "exit": ex["exit"], "walk_metres": round(total),
            "walk_seconds": seconds, "walk_minutes": round(seconds / 60),
            "network_metres": round(best["net"]), "start_gap_m": round(s_gap),
            "end_gap_m": round(best["e_gap"]),
            "straight_line_m": round(geo.straight_m(s_lat, s_lon, ex["lat"], ex["lon"])),
            "exits_considered": len(cands), "coords": line, "segments": segments,
            "start_note": start_note, "road_crossings": used,
            "barrier_crossings": ([] if barriers is None
                                  else walk_barriers.crossings(segments, barriers, tags))}


def barrier_snapshot_path(root, release, outlines, cfg):
    """The barrier snapshot `run` reads: the frozen pin, else the latest of this query."""
    from pipeline.derived import walk_barriers
    pins = inputs.pinned(root, release)
    if pins is not None:
        if walk_barriers.SNAPSHOT not in pins:
            raise WalkError(f"{release} is frozen but inputs.csv pins no {walk_barriers.SNAPSHOT}")
        return pins[walk_barriers.SNAPSHOT]
    return walk_barriers.snapshot_path(root, release, outlines, cfg)


def compute(root, release, sites_, cfg, path, barrier_path, start="point"):
    """(table rows, detail rows) for `sites_` (dicts with project_id, project_name, lat, lon,
    outline, basis) over the network snapshot at `path`, with the barriers of the snapshot at
    `barrier_path`."""
    from pipeline.derived import walk_barriers
    if start != "point":
        raise WalkError("walks start from the site point only")
    exits_path, exits = walk_to_mrt.load_exits(root, release)
    data = osm.load(root, path)
    tags = walk_barriers.way_tags(data)
    barriers = walk_barriers.barrier_lines(osm.load(root, barrier_path))
    box_of = dict(boxes({s["project_name"]: s["outline"] for s in sites_}, cfg["snapshot_pad_m"]))
    rows, detail = [], []
    for s in sites_:
        try:
            b = nearest_walk(data, s["lat"], s["lon"], box_of[s["project_name"]], exits, cfg,
                             barriers, tags)
        except WalkError as e:
            raise WalkError(f"{s['project_name']}: {e}")
        rows.append({"project_id": s["project_id"], "station_name": b["station"],
                     "exit_code": b["exit"], "walk_minutes": b["walk_minutes"],
                     "walk_metres": b["walk_metres"], "start_point": STARTS[start],
                     "start_point_basis": s.get("basis", ""), "start_gap_m": b["start_gap_m"],
                     "route_source": ROUTE_SOURCE,
                     "source_ref": f"{exits_path}; {path}; {barrier_path}"})
        detail.append({"project_id": s["project_id"], "project_name": s["project_name"],
                       "start": STARTS[start], "station_name": b["station"],
                       "exit_code": b["exit"], "walk_minutes": b["walk_minutes"],
                       "walk_metres": b["walk_metres"], "walk_seconds": b["walk_seconds"],
                       "network_metres": b["network_metres"], "start_gap_m": b["start_gap_m"],
                       "end_gap_m": b["end_gap_m"], "straight_line_m": b["straight_line_m"],
                       "exits_considered": b["exits_considered"], "start_lat": s["lat"],
                       "start_lon": s["lon"], "start_note": b["start_note"],
                       "barrier_crossings": json.dumps(b["barrier_crossings"],
                                                       separators=(",", ":")),
                       "road_crossings": json.dumps(b["road_crossings"], separators=(",", ":")),
                       "route": json.dumps(b["coords"], separators=(",", ":"))})
    return rows, detail
