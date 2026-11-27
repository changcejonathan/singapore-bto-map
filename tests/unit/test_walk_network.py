"""The OSM walking-network router (pipeline/derived/walk_network.py) on small made-up networks:
no snapshot, no network access, no OneMap."""
import json
import math

import pytest

from pipeline.derived import walk_network as wn
from pipeline.derived.walk_to_mrt import WalkError

LAT0, LON0 = 1.35, 103.8
M = 6371000 * math.pi / 180          # metres per degree of latitude
CFG = {"snapshot_pad_m": 2500, "edge_guard_m": 200, "metres_per_minute": 80,
       "way_filter": '["highway"]["foot"!~"no"]'}


def ll(x, y):
    """(lat, lon) of a point x metres east and y metres north of (LAT0, LON0)."""
    return LAT0 + y / M, LON0 + x / (M * math.cos(math.radians(LAT0)))


def way(wid, nodes):
    """A way through [(node id, x, y)]."""
    return {"type": "way", "id": wid, "nodes": [n for n, _, _ in nodes],
            "geometry": [dict(zip(("lat", "lon"), ll(x, y))) for _, x, y in nodes]}


def exit_(station, code, x, y):
    lat, lon = ll(x, y)
    return {"station": station, "exit": code, "lat": lat, "lon": lon}


def box(half_m):
    s, w = ll(-half_m, -half_m)
    n, e = ll(half_m, half_m)
    return s, w, n, e


def walk(ways, exits, half_m=3000, start=(0, 30), cfg=CFG):
    lat, lon = ll(*start)
    return wn.nearest_walk({"elements": ways}, lat, lon, box(half_m), exits, cfg)


STREET = way(1, [(1, -100, 0), (2, 0, 0), (3, 100, 0), (4, 200, 0), (5, 300, 0)])


def test_gaps_added_back_and_timed_at_80_m_a_minute():
    b = walk([STREET], [exit_("A MRT STATION", "Exit 1", 300, -10)])
    assert (b["start_gap_m"], b["network_metres"], b["end_gap_m"]) == (30, 300, 10)
    assert b["walk_metres"] == 340
    assert b["walk_seconds"] == round(340 * 60 / 80) == 255
    assert b["walk_minutes"] == 4
    assert b["straight_line_m"] == round(math.hypot(300, 40))
    assert b["exits_considered"] == 1
    # start, its snapped point (node 2, not repeated), nodes 3 and 4, the exit's snapped
    # point (node 5's place), the exit
    assert len(b["coords"]) == 6
    assert b["coords"][0] == [ll(0, 30)[1], ll(0, 30)[0]]
    assert b["coords"][-1] == [ll(300, -10)[1], ll(300, -10)[0]]
    # segments: the two gap legs have no way, every piece in between is on way 1
    assert [s[4] for s in b["segments"]][0] is None and b["segments"][-1][4] is None
    assert {s[4] for s in b["segments"][1:-1]} == {1}
    assert b["segments"][0][:2] == b["coords"][0] and b["segments"][-1][2:4] == b["coords"][-1]


def test_nearest_by_walk_not_by_straight_line():
    # exit A is 150 m from the start in a straight line, but its path joins the street 1 km
    # east; exit B is 400 m along the street
    ways = [way(1, [(1, -100, 0), (2, 0, 0), (3, 400, 0), (4, 1000, 0)]),
            way(2, [(4, 1000, 0), (5, 1000, 180), (6, 0, 180)])]
    b = walk(ways, [exit_("A MRT STATION", "A", 0, 180), exit_("B MRT STATION", "B", 400, -5)])
    assert (b["station"], b["exit"]) == ("B MRT STATION", "B")
    assert b["exits_considered"] == 2


def test_isolated_scrap_of_path_is_ignored():
    # a 20 m scrap right beside the start, joined to nothing
    scrap = way(9, [(90, -10, 25), (91, 10, 25)])
    b = walk([STREET, scrap], [exit_("A MRT STATION", "Exit 1", 300, -10)])
    assert b["start_gap_m"] == 30


def test_start_and_exit_on_the_same_edge():
    b = walk([STREET], [exit_("A MRT STATION", "Exit 1", 60, 5)])
    assert b["network_metres"] == 60
    assert b["walk_metres"] == 30 + 60 + 5
    assert len(b["coords"]) == 4     # start, both snapped points, exit


def test_ties_go_to_station_then_exit_code():
    exits = [exit_("B MRT STATION", "Exit 1", 300, -10), exit_("A MRT STATION", "Exit 2", 300, -10),
             exit_("A MRT STATION", "Exit 1", 300, -10)]
    b = walk([STREET], exits)
    assert (b["station"], b["exit"]) == ("A MRT STATION", "Exit 1")


def test_only_exits_inside_the_box_are_candidates():
    with pytest.raises(WalkError, match="no MRT exit inside"):
        walk([STREET], [exit_("A MRT STATION", "Exit 1", 5000, 0)], half_m=3000)


def test_route_near_the_snapshot_edge_fails():
    with pytest.raises(WalkError, match="within .* m of the snapshot's edge"):
        walk([STREET], [exit_("A MRT STATION", "Exit 1", 300, -10)], half_m=450)


def test_walk_longer_than_the_reach_of_the_box_fails():
    # a winding path inside the box's guard: 2.2 km of walking from a start 600 m from the edge
    ways = [way(1, [(1, 0, 0), (2, 300, 0), (3, 300, 300), (4, -300, 300), (5, -300, -300),
                    (6, 100, -300)])]
    with pytest.raises(WalkError, match="not shorter than"):
        walk(ways, [exit_("A MRT STATION", "Exit 1", 100, -300)], half_m=600, start=(0, 0))


def test_same_answer_every_time():
    ways = [STREET, way(2, [(3, 100, 0), (7, 100, -200), (8, 300, -200)])]
    exits = [exit_("A MRT STATION", "Exit 1", 300, -10), exit_("C MRT STATION", "Exit 3", 300, -210)]
    assert walk(ways, exits) == walk(ways, exits)


def test_ways_without_node_ids_stop():
    bad = {**STREET, "nodes": STREET["nodes"][:-1]}
    with pytest.raises(WalkError, match="don't line up"):
        walk([bad], [exit_("A MRT STATION", "Exit 1", 300, -10)])


@pytest.mark.parametrize("key,value", [("metres_per_minute", 0), ("edge_guard_m", None),
                                       ("snapshot_pad_m", "2500"), ("edge_guard_m", 3000)])
def test_network_settings_checked(key, value):
    with pytest.raises(WalkError):
        wn.network_settings({"walk_to_mrt": {"osm_network": {**CFG, key: value}}})


def test_query_is_one_union_of_padded_boxes_in_name_order():
    sq = lambda x, y: {"type": "Polygon", "coordinates": [[[ll(x, y)[1], ll(x, y)[0]],
                       [ll(x + 50, y)[1], ll(x + 50, y)[0]], [ll(x, y + 50)[1], ll(x, y + 50)[0]],
                       [ll(x, y)[1], ll(x, y)[0]]]]}
    q = wn.network_query({"Zeta": sq(0, 0), "Alpha": sq(5000, 0)}, CFG)
    assert q.startswith("[out:json][timeout:300];(") and q.endswith(");out geom;")
    parts = q.split("(", 1)[1].rsplit(");", 1)[0].split(";")
    parts = [p for p in parts if p]
    assert len(parts) == 2 and all(p.startswith('way["highway"]["foot"!~"no"](') for p in parts)
    # Alpha's box (east) first, padded by 2.5 km
    west = float(parts[0].split("(")[1].split(",")[1])
    assert west == pytest.approx(ll(5000 - 2500, 0)[1], abs=1e-6)


def test_compute_rows(monkeypatch):
    outline = {"type": "Polygon", "coordinates": [[[ll(-20, 20)[1], ll(-20, 20)[0]],
               [ll(20, 20)[1], ll(20, 20)[0]], [ll(20, 40)[1], ll(20, 40)[0]],
               [ll(-20, 20)[1], ll(-20, 20)[0]]]]}
    lat, lon = ll(0, 30)
    monkeypatch.setattr(wn.walk_to_mrt, "load_exits", lambda root, release: (
        "data/raw/datagovsg/exits.geojson", [exit_("A MRT STATION", "Exit 1", 300, -10)]))
    files = {"net.json": {"elements": [STREET]}, "bar.json": {"elements": []}}
    monkeypatch.setattr(wn.osm, "load", lambda root, path: files[path.rsplit("/", 1)[-1]])
    site = {"project_id": "2026-11_X_1", "project_name": "X", "lat": lat, "lon": lon,
            "outline": outline, "basis": "osm_outline_centroid_v3"}
    rows, detail = wn.compute(None, "2026-11", [site], CFG, "data/raw/osm/2026-11/net.json",
                              "data/raw/osm/2026-11/bar.json")
    assert rows[0]["route_source"] == wn.ROUTE_SOURCE
    assert rows[0]["source_ref"] == ("data/raw/datagovsg/exits.geojson; "
                                     "data/raw/osm/2026-11/net.json; data/raw/osm/2026-11/bar.json")
    assert rows[0]["start_point_basis"] == "osm_outline_centroid_v3"
    assert list(detail[0]) == wn.DETAIL_COLUMNS
    assert json.loads(detail[0]["route"])[0] == [lon, lat]
    assert (detail[0]["start_note"], detail[0]["barrier_crossings"]) == ("", "[]")
    with pytest.raises(WalkError, match="site point only"):
        wn.compute(None, "2026-11", [site], CFG, "x", "y", start="edge")


CANAL = {"type": "way", "id": 50, "tags": {"waterway": "canal", "name": "Canal"},
         "geometry": [dict(zip(("lat", "lon"), ll(x, 15))) for x in (-500, 500)]}
FAR_SIDE = way(1, [(1, -300, 0), (2, 0, 0), (3, 300, 0)])                     # 30 m, across
NEAR_SIDE = way(2, [(1, -300, 0), (4, -300, 80), (5, 0, 80), (6, 300, 80), (3, 300, 0)])  # 50 m


def test_start_snaps_to_the_nearest_path_its_leg_reaches_without_crossing_water():
    from pipeline.derived import walk_barriers
    exits = [exit_("A MRT STATION", "Exit 1", 300, -10)]
    barriers = walk_barriers.barrier_lines({"elements": [CANAL]})
    plain = walk([FAR_SIDE, NEAR_SIDE], exits)
    assert plain["start_gap_m"] == 30                      # straight across the canal
    lat, lon = ll(0, 30)
    b = wn.nearest_walk({"elements": [FAR_SIDE, NEAR_SIDE]}, lat, lon, box(3000), exits, CFG,
                        barriers)
    assert b["start_gap_m"] == 50
    assert b["start_note"].startswith("nearest path way/1, 30 m away, is across waterway=canal")
    assert "the start leg goes to way/2, 50 m away" in b["start_note"]
    # the start leg is clear, but way 2 itself crosses the canal unbridged on its way down to
    # node 3: that is reported, never hidden
    assert [c["on"] for c in b["barrier_crossings"]] == ["way/2"]
    assert b["barrier_crossings"][0]["barrier"] == "waterway=canal Canal"


def test_walks_list_the_road_crossings_they_use():
    zebra = way(3, [(3, 100, 0), (7, 100, -20)])
    zebra["tags"] = {"highway": "footway", "footway": "crossing", "crossing": "unmarked"}
    rest = way(4, [(7, 100, -20), (8, 300, -20)])
    b = walk([way(1, [(1, -100, 0), (2, 0, 0), (3, 100, 0)]), zebra, rest],
             [exit_("A MRT STATION", "Exit 1", 300, -25)])
    assert [(c["way"], c["crossing"]) for c in b["road_crossings"]] == [("way/3", "unmarked")]


def test_run_needs_a_snapshot_of_the_same_query(monkeypatch):
    monkeypatch.setattr(wn.inputs, "pinned", lambda root, release: None)
    monkeypatch.setattr(wn.osm, "latest", lambda root, release, name: None)
    with pytest.raises(WalkError, match="run walk-network 2026-11"):
        wn.snapshot_path(None, "2026-11", "q")
    monkeypatch.setattr(wn.osm, "latest", lambda root, release, name: {"path": "p.json"})
    monkeypatch.setattr(wn.osm, "query_of", lambda root, path: "older query")
    with pytest.raises(WalkError, match="run walk-network"):
        wn.snapshot_path(None, "2026-11", "q")
    monkeypatch.setattr(wn.osm, "query_of", lambda root, path: "q")
    assert wn.snapshot_path(None, "2026-11", "q") == "p.json"
    monkeypatch.setattr(wn.inputs, "pinned", lambda root, release: {"osm_walk_network": "f.json"})
    assert wn.snapshot_path(None, "2026-11", "other") == "f.json"


def test_extra_filters_join_the_union_for_every_box():
    sq = {"type": "Polygon", "coordinates": [[[LON0, LAT0], [LON0 + .001, LAT0],
                                              [LON0, LAT0 + .001], [LON0, LAT0]]]}
    cfg = {**CFG, "extra_way_filters": ['["highway"="cycleway"]["foot"~"^(yes|designated)$"]']}
    q = wn.network_query({"A": sq, "B": sq}, cfg)
    assert q.count('way["highway"]["foot"!~"no"](') == 2
    assert q.count('way["highway"="cycleway"]["foot"~"^(yes|designated)$"](') == 2
    with pytest.raises(WalkError, match="must start with"):
        wn.network_settings({"walk_to_mrt": {"osm_network": {**CFG, "extra_way_filters": ["x"]}}})


def test_a_new_snapshot_superseding_one_needs_a_reason(monkeypatch):
    sq = {"type": "Polygon", "coordinates": [[[LON0, LAT0], [LON0 + .001, LAT0],
                                              [LON0, LAT0 + .001], [LON0, LAT0]]]}
    monkeypatch.setattr("pipeline.config.load_settings",
                        lambda root: {"walk_to_mrt": {"osm_network": CFG}})
    monkeypatch.setattr(wn, "release_outlines", lambda root, release: {"A": sq})
    monkeypatch.setattr(wn.osm, "latest", lambda root, release, name: {"path": "old.json"})
    monkeypatch.setattr(wn.osm, "query_of", lambda root, path: "an older query")
    taken = []
    monkeypatch.setattr(wn.osm, "snapshot", lambda root, release, name, query, note="":
                        taken.append(note) or {"path": "new.json", "bytes": 1})
    monkeypatch.setattr(wn.osm, "load", lambda root, path: {"elements": []})
    with pytest.raises(WalkError, match="give --reason"):
        wn.fetch(None, "2026-11", say=lambda s: None)
    assert wn.fetch(None, "2026-11", reason="filter changed", say=lambda s: None) == "new.json"
    assert taken == ["supersedes old.json: filter changed"]
