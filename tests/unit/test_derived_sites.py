"""Block 5: site points (rule v3), OSM outlines and walks to MRT, on real excerpts
(tests/fixtures/make_site_fixtures.py): the June 2026 OSM snapshot's elements, its walking
network and barriers, and the MRT exits near Berlayar Rise and Lakeview Cascadia. The OneMap
tests (rules v1 / v2, the OneMap fallback and walks) were removed with the OneMap client in
osm-walks step 5."""
import json
import shutil

import pytest
from conftest import REPO

from pipeline import geo, manifest
from pipeline.clients import osm
from pipeline.derived import site_location
from pipeline.sources import read_csv, write_csv

FIX = REPO / "tests" / "fixtures" / "2026-06"
R = "2026-06"
ROSTER = [{"project_id": "2026-06_BISHAN_1", "release": R, "town": "Bishan",
           "project_name": "Lakeview Cascadia"},
          {"project_id": "2026-06_BUKIT-MERAH_1", "release": R, "town": "Bukit Merah",
           "project_name": "Berlayar Rise"}]
SITE_COLS = ["release", "project_name", "lat", "lon", "location_method", "osm_id",
             "outline_method", "osm_snapshot", "bounding_roads", "road_check_exceptions",
             "plan_ref", "confirmed_by",
             "confirmed_on", "notes"]


class Resp:
    def __init__(self, body, status=200):
        self.content, self.status_code = body, status


@pytest.fixture
def site_repo(repo):
    exits = repo / "data" / "raw" / "datagovsg" / "mrt_station_exits.geojson"
    exits.parent.mkdir(parents=True)
    shutil.copy(FIX / "mrt_exits_excerpt.geojson", exits)
    manifest.append(repo, [{**{f: "" for f in manifest.FIELDS},
                            "path": "data/raw/datagovsg/mrt_station_exits.geojson",
                            "sha256": manifest.sha256_file(exits), "bytes": exits.stat().st_size,
                            "source_name": "mrt_station_exits", "retrieved_at": "2026-10-27"}])
    (repo / "data" / "processed" / R).mkdir(parents=True)
    write_csv(repo / "data" / "processed" / R / "projects.csv", list(ROSTER[0]), ROSTER)
    (repo / "data" / "curated").mkdir()
    write_csv(repo / "data" / "curated" / "site_locations.csv", SITE_COLS, [])
    return repo


def outline_post(names=None):
    body = (FIX / "osm_site_outlines_excerpt.json").read_bytes()
    return lambda u, q: Resp(body)


def run_locate(root, monkeypatch, post=None):
    real = osm.snapshot
    monkeypatch.setattr(osm, "snapshot", lambda *a, **k: real(*a, post=post or outline_post(), **k))
    return site_location.locate(root, R, say=lambda s: None)


def elements():
    return json.loads((FIX / "osm_site_outlines_excerpt.json").read_bytes())["elements"]


def v3_of(name):
    """(lat, lon) rule v3 gives `name` from the fixture outline, as locate writes them."""
    el = {e["tags"]["name"]: e for e in elements()}[name]
    lat, lon, _, _ = site_location.v3_point(osm.element_geometry(el),
                                            site_location.element_id(el), 1)
    return lat, lon


# ---------------------------------------------------------------- geometry

def test_real_way_is_a_closed_polygon_holding_its_site_point():
    by_name = {e["tags"]["name"]: e for e in elements()}
    shape = osm.element_geometry(by_name["Berlayar Rise"])
    assert shape["type"] == "Polygon"
    ring = shape["coordinates"][0]
    assert ring[0] == ring[-1]
    lat, lon = v3_of("Berlayar Rise")
    assert geo.contains(shape, lon, lat)
    lat, lon = v3_of("Lakeview Cascadia")
    assert not geo.contains(shape, lon, lat)
    assert round(geo.area_m2(ring[:-1]) / 10000, 2) == 6.24   # PoC: 6.24 ha


def test_multipolygon_point_passes_inside_any_ring():
    sq = lambda x, y: [[x, y], [x + .001, y], [x + .001, y + .001], [x, y + .001], [x, y]]
    rel = {"type": "relation", "id": 1, "tags": {"type": "multipolygon"}, "members": [
        {"type": "way", "role": "outer", "geometry": [{"lon": x, "lat": y} for x, y in sq(103.8, 1.3)[:3]]},
        {"type": "way", "role": "outer", "geometry": [{"lon": x, "lat": y} for x, y in sq(103.8, 1.3)[2:]]},
        {"type": "way", "role": "outer", "geometry": [{"lon": x, "lat": y} for x, y in sq(103.81, 1.3)]}]}
    shape = osm.element_geometry(rel)
    assert shape["type"] == "MultiPolygon" and len(shape["coordinates"]) == 2
    assert geo.contains(shape, 103.8105, 1.3005) and geo.contains(shape, 103.8005, 1.3005)
    assert not geo.contains(shape, 103.805, 1.3005)


def test_unclosable_relation_fails():
    rel = {"type": "relation", "id": 9, "tags": {"type": "multipolygon"}, "members": [
        {"type": "way", "role": "outer", "geometry": [{"lon": 103.8, "lat": 1.3}, {"lon": 103.81, "lat": 1.3}]}]}
    with pytest.raises(osm.OSMError, match="does not close"):
        osm.element_geometry(rel)


def test_road_distance_to_outline_edge():
    shape = {"type": "Polygon", "coordinates": [[[103.8, 1.3], [103.801, 1.3], [103.801, 1.301],
                                                 [103.8, 1.301], [103.8, 1.3]]]}
    # a road 0.0004 deg (about 44 m) south of the south edge, running east-west
    d = geo.line_to_boundary_m(shape, [[[103.7995, 1.2996], [103.8015, 1.2996]]])
    assert 44 <= d <= 45
    assert geo.line_to_boundary_m(shape, [[[103.8005, 1.2995], [103.8005, 1.3005]]]) == 0.0


# ---------------------------------------------------------------- point rule

def test_point_rule_is_v3_only_and_basis_records_it():
    from pipeline.derived import stage
    assert site_location.point_rule({"site_point_rule": {"default": "v3"}}, "2026-11") == "v3"
    for bad in ({}, {"site_point_rule": {"default": "v1"}},
                {"site_point_rule": {"default": "v3", "releases": {"2026-06": "v2"}}}):
        with pytest.raises(site_location.LocateError, match="only 'v3' is supported"):
            site_location.point_rule(bad, "2026-06")
    assert stage._basis({"location_method": "osm_outline_centroid"}) == "osm_outline_centroid_v3"
    assert stage._basis({"location_method": "osm_outline_inside_point"}) == (
        "osm_outline_inside_point_v3")
    assert stage._basis({"location_method": "manual"}) == "manual"


# ---------------------------------------------------------------- same-name outlines

def _twin(data, name, dlon):
    """A copy of `name`'s element shifted dlon degrees east, with a new id."""
    el = next(e for e in data["elements"] if e["tags"]["name"] == name)
    twin = {**el, "id": el["id"] + 1,
            "geometry": [{"lon": p["lon"] + dlon, "lat": p["lat"]} for p in el["geometry"]]}
    data["elements"].append(twin)
    return el, twin


def test_same_name_outlines_stop_unless_one_is_keyed():
    data = {"elements": elements()}
    el, twin = _twin(data, "Berlayar Rise", 0.01)        # ~1.1 km east
    found, problems, chosen = site_location.match_outlines(data, ["Berlayar Rise"])
    assert not found and not chosen
    assert problems["Berlayar Rise"] == [f"way/{el['id']}", f"way/{twin['id']}"]
    found, problems, chosen = site_location.match_outlines(
        data, ["Berlayar Rise"], {"Berlayar Rise": f"way/{twin['id']}"})
    assert found["Berlayar Rise"]["id"] == twin["id"] and not problems


def test_confirmed_row_with_same_values_gets_only_its_point_note_updated(site_repo, monkeypatch):
    assert run_locate(site_repo, monkeypatch) == 0                # writes both rows
    path = site_repo / "data/curated/site_locations.csv"
    cols, rows = read_csv(path)
    for r in rows:
        r.update(confirmed_by="me", confirmed_on="2026-11-07",
                 notes=r["notes"].replace("Point: ", "Point: old wording ") + "; Hand note.")
    write_csv(path, cols, rows)
    before = {r["project_name"]: r for r in rows}
    assert run_locate(site_repo, monkeypatch) == 0
    after = {r["project_name"]: r for r in read_csv(path)[1]}
    for n, r in after.items():
        assert {k: v for k, v in r.items() if k != "notes"} == {
            k: v for k, v in before[n].items() if k != "notes"}
        assert "old wording" not in r["notes"] and r["notes"].endswith("; Hand note.")


# ---------------------------------------------------------------- locate end to end

def test_locate_snapshots_osm_and_writes_proposals(site_repo, monkeypatch):
    assert run_locate(site_repo, monkeypatch) == 0
    snaps = [r for r in manifest.read(site_repo) if r["source_name"] == "osm_site_outlines"]
    assert sorted(r["path"].rsplit(".", 1)[1] for r in snaps) == ["json", "overpassql"]
    assert all(r["release"] == R and "ODbL" in r["notes"] for r in snaps)
    rows = {r["project_name"]: r for r in read_csv(site_repo / "data/curated/site_locations.csv")[1]}
    b = rows["Berlayar Rise"]
    lat, lon = v3_of("Berlayar Rise")
    assert (b["lat"], b["lon"], b["osm_id"], b["outline_method"]) == (
        str(lat), str(lon), "way/1423013740", "osm_way")
    assert b["osm_snapshot"].startswith("data/raw/osm/2026-06/osm_site_outlines_")
    assert b["confirmed_by"] == b["confirmed_on"] == ""
    checks = read_csv(site_repo / "data/interim" / R / "site_location_checks.csv")[1]
    assert {c["detail"] for c in checks if c["check"] == "bounding roads along outline"} == {
        "not run (none keyed)"}
    # a second run reuses the snapshot (same query) instead of taking another
    assert run_locate(site_repo, monkeypatch, post=lambda u, q: pytest.fail("refetched")) == 0


def test_no_outline_stops_and_writes_nothing(site_repo, monkeypatch):
    data = json.loads((FIX / "osm_site_outlines_excerpt.json").read_bytes())
    data["elements"] = [e for e in data["elements"] if e["tags"]["name"] != "Berlayar Rise"]
    with pytest.raises(site_location.LocateError,
                       match="Berlayar Rise: no OSM outline: .*stopped, no point is invented"):
        run_locate(site_repo, monkeypatch, post=lambda u, q: Resp(json.dumps(data).encode()))
    assert read_csv(site_repo / "data/curated/site_locations.csv")[1] == []


def test_two_outlines_stop(site_repo, monkeypatch):
    data = json.loads((FIX / "osm_site_outlines_excerpt.json").read_bytes())
    dup = dict(next(e for e in data["elements"] if e["tags"]["name"] == "Berlayar Rise"), id=1)
    data["elements"].append(dup)
    with pytest.raises(site_location.LocateError, match=r"Berlayar Rise: 2 OSM .*way/1\b"):
        run_locate(site_repo, monkeypatch, post=lambda u, q: Resp(json.dumps(data).encode()))


def test_confirmed_row_is_never_overwritten(site_repo, monkeypatch):
    write_csv(site_repo / "data/curated/site_locations.csv", SITE_COLS,
              [{**{c: "" for c in SITE_COLS}, "release": R, "project_name": "Berlayar Rise",
                "lat": "1.27", "lon": "103.81", "confirmed_by": "me", "confirmed_on": "2026-11-06"}])
    assert run_locate(site_repo, monkeypatch) == 0
    rows = {r["project_name"]: r for r in read_csv(site_repo / "data/curated/site_locations.csv")[1]}
    assert (rows["Berlayar Rise"]["lat"], rows["Berlayar Rise"]["osm_id"]) == ("1.27", "")
    assert rows["Lakeview Cascadia"]["lat"] == str(v3_of("Lakeview Cascadia")[0])


def test_overpass_error_saves_nothing(site_repo, monkeypatch):
    with pytest.raises(osm.OSMError, match="overpass-api.de: HTTP 502; overpass.kumi.systems: HTTP 502"):
        run_locate(site_repo, monkeypatch, post=lambda u, q: Resp(b"", 502))
    assert not (site_repo / "data" / "raw" / "osm").exists()


# ---------------------------------------------------------------- outline centroid

def test_centroid_of_square_and_of_concave_shape():
    sq = {"type": "Polygon", "coordinates": [[[103.8, 1.3], [103.802, 1.3], [103.802, 1.302],
                                              [103.8, 1.302], [103.8, 1.3]]]}
    lon, lat = geo.centroid(sq)
    assert (round(lon, 9), round(lat, 9)) == (103.801, 1.301)
    # a U: its centroid falls in the notch, outside the shape
    u = {"type": "Polygon", "coordinates": [[[0, 0], [3, 0], [3, 3], [2, 3], [2, 1], [1, 1],
                                             [1, 3], [0, 3], [0, 0]]]}
    lon, lat = geo.centroid(u)
    assert round(lon, 9) == 1.5 and not geo.contains(u, lon, lat)
    # a hole on the left pulls the centroid right
    holed = {"type": "Polygon", "coordinates": [
        [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]], [[0.5, 1], [1.5, 1], [1.5, 3], [0.5, 3], [0.5, 1]]]}
    assert geo.centroid(holed)[0] > 2


def test_centroid_of_the_real_berlayar_rise_outline_is_inside():
    shape = osm.element_geometry({e["tags"]["name"]: e for e in elements()}["Berlayar Rise"])
    lat, lon = site_location.centroid_point(shape)
    assert geo.contains(shape, lon, lat)


def test_locate_writes_the_point_note_after_a_hand_note_once(site_repo, monkeypatch):
    write_csv(site_repo / "data/curated/site_locations.csv", SITE_COLS,
              [{**{c: "" for c in SITE_COLS}, "release": R, "project_name": "Berlayar Rise",
                "notes": "Keyed by hand."}])
    assert run_locate(site_repo, monkeypatch) == 0
    b = {r["project_name"]: r for r in read_csv(site_repo / "data/curated/site_locations.csv")[1]}[
        "Berlayar Rise"]
    assert b["location_method"] == "osm_outline_centroid" and b["osm_id"] == "way/1423013740"
    assert b["notes"] == ("Point: v3: area-weighted centre of OSM outline way/1423013740.; "
                          "Keyed by hand.")
    # a rerun replaces the point note, keeping the hand note once
    assert run_locate(site_repo, monkeypatch) == 0
    again = {r["project_name"]: r for r in read_csv(site_repo / "data/curated/site_locations.csv")[1]}
    assert again["Berlayar Rise"]["notes"].count("Keyed by hand.") == 1
    assert again["Berlayar Rise"]["notes"].count("Point: ") == 1


# ---------------------------------------------------------------- notes and road exceptions

def test_point_note_is_replaced_in_place_and_hand_notes_kept():
    june = ("Point: v3: area-weighted centre of OSM outline way/1.; Admiralty Lane and "
            "Admiralty Walk are marked as future roads. Blank table cells read as no units.")
    again = site_location.with_point_note(june, "v3: area-weighted centre of OSM outline way/2")
    assert again == june.replace("way/1", "way/2")
    assert site_location.with_point_note("North side is private housing.", "v3: x") == (
        "Point: v3: x.; North side is private housing.")
    assert site_location.with_point_note("", "x") == "Point: x."
    # a case with dots inside names (settings.yaml keys) is still one point note
    case = "outline from settings.yaml site_point_rule.inside_point_tolerance_m"
    note = site_location.with_point_note("Hand.", case)
    assert site_location.split_notes(note) == (f"Point: {case}.", "Hand.")
    with pytest.raises(site_location.LocateError, match="can't be told apart"):
        site_location.point_note("near St. George's Road")


def test_road_check_exceptions_parse_and_refuse_bad_entries():
    from pipeline import sites
    roads = ["Yishun Walk", "Yishun Street 82"]
    v = "Yishun Street 82=Marked under construction on the site plan; not in OSM as of 2026-11-06"
    assert sites.road_check_exceptions(v, roads) == {
        "Yishun Street 82": "Marked under construction on the site plan; not in OSM as of 2026-11-06"}
    assert sites.road_check_exceptions("", roads) == {}
    for bad in ["Yishun Street 82", "Yishun Street 82=", "=why", "Other Road=why",
                "Yishun Walk=a|Yishun Walk=b"]:
        with pytest.raises(sites.SiteFieldError):
            sites.road_check_exceptions(bad, roads)


def test_road_checks_tell_not_found_from_too_far_and_mark_exceptions(monkeypatch):
    sq = {"type": "Polygon", "coordinates": [[[103.8, 1.3], [103.801, 1.3], [103.801, 1.301],
                                              [103.8, 1.301], [103.8, 1.3]]]}
    way = lambda name, lat: {"type": "way", "tags": {"name": name},
                             "geometry": [{"lon": 103.7995, "lat": lat}, {"lon": 103.8015, "lat": lat}]}
    data = {"elements": [way("Near Road", 1.2998), way("Far Road", 1.2992)]}   # ~22 m, ~89 m
    monkeypatch.setattr(osm, "load", lambda root, path: data)
    st = {"bounding_road_max_m": 50, "road_search_pad_m": 300}
    roads = {"P": ["Near Road", "Far Road", "New Road"]}
    plain = {c["check"]: c for c in site_location.road_checks(None, "snap", roads, {"P": sq}, st)}
    assert plain["bounding road Near Road"]["ok"] is True
    assert plain["bounding road Far Road"]["ok"] is False
    assert plain["bounding road Far Road"]["detail"].startswith("road too far: 89.0 m from the outline edge")
    assert plain["bounding road New Road"]["ok"] is False
    assert plain["bounding road New Road"]["detail"].startswith("road not found in OSM: ")
    exc = {"P": {"Far Road": "park inside the plan boundary", "New Road": "future road",
                 "Near Road": "not needed"}}
    got = {c["check"]: c for c in site_location.road_checks(None, "snap", roads, {"P": sq}, st, exc)}
    assert got["bounding road Far Road"]["ok"] == "exception"
    assert got["bounding road Far Road"]["detail"].endswith("reviewed by user: park inside the plan boundary")
    assert got["bounding road New Road"]["ok"] == "exception"
    assert got["bounding road New Road"]["detail"].startswith("road not found in OSM")
    assert got["bounding road Near Road"]["ok"] is True and "not needed" in got["bounding road Near Road"]["detail"]
    assert [site_location.ok_text(c["ok"]) for c in got.values()] == ["pass", "exception", "exception"]


def test_locate_writes_when_the_only_road_failure_is_an_exception(site_repo, monkeypatch):
    # Berlayar Rise with one real-looking road that OSM lacks: FAIL, then exception
    row = {**{c: "" for c in SITE_COLS}, "release": R, "project_name": "Berlayar Rise",
           "bounding_roads": "Future Road"}
    write_csv(site_repo / "data/curated/site_locations.csv", SITE_COLS, [row])
    roads_body = b'{"elements": []}'
    outline_body = (FIX / "osm_site_outlines_excerpt.json").read_bytes()
    post = lambda u, q: Resp(roads_body if "highway" in q else outline_body)
    assert run_locate(site_repo, monkeypatch, post=post) == 1
    assert read_csv(site_repo / "data/curated/site_locations.csv")[1][0]["lat"] == ""
    write_csv(site_repo / "data/curated/site_locations.csv", SITE_COLS,
              [{**row, "road_check_exceptions": "Future Road=marked as a future road"}])
    assert run_locate(site_repo, monkeypatch, post=post) == 0
    rows = {r["project_name"]: r for r in read_csv(site_repo / "data/curated/site_locations.csv")[1]}
    assert rows["Berlayar Rise"]["lat"] == str(v3_of("Berlayar Rise")[0])
    assert rows["Berlayar Rise"]["road_check_exceptions"] == "Future Road=marked as a future road"
    checks = read_csv(site_repo / "data/interim" / R / "site_location_checks.csv")[1]
    assert [c["ok"] for c in checks if c["check"] == "bounding road Future Road"] == ["exception"]


def test_an_exception_for_a_road_not_keyed_stops(site_repo, monkeypatch):
    write_csv(site_repo / "data/curated/site_locations.csv", SITE_COLS,
              [{**{c: "" for c in SITE_COLS}, "release": R, "project_name": "Berlayar Rise",
                "road_check_exceptions": "Telok Blangah Road=why"}])
    with pytest.raises(site_location.LocateError, match="isn't in bounding_roads"):
        run_locate(site_repo, monkeypatch)


# ---------------------------------------------------------------- Overpass fallback

def test_endpoints_are_tried_in_settings_order_and_the_answering_host_recorded(site_repo, monkeypatch):
    """overpass-api.de fails (502, as on 2026-11-06); the mirror answers."""
    tried = []
    body = (FIX / "osm_site_outlines_excerpt.json").read_bytes()

    def post(url, q):
        tried.append(url)
        return Resp(b"", 502) if "overpass-api.de" in url else Resp(body)
    assert run_locate(site_repo, monkeypatch, post=post) == 0
    assert tried == ["https://overpass-api.de/api/interpreter",
                     "https://overpass.kumi.systems/api/interpreter"]
    rows = [r for r in manifest.read(site_repo) if r["source_name"] == "osm_site_outlines"]
    assert {r["source_url"] for r in rows} == {"https://overpass.kumi.systems/api/interpreter"}
    assert all("answered by overpass.kumi.systems" in r["notes"]
               and "failed first: overpass-api.de: HTTP 502" in r["notes"] for r in rows)


def test_first_endpoint_answering_stops_there(site_repo, monkeypatch):
    tried = []
    body = (FIX / "osm_site_outlines_excerpt.json").read_bytes()
    run_locate(site_repo, monkeypatch, post=lambda u, q: tried.append(u) or Resp(body))
    assert tried == ["https://overpass-api.de/api/interpreter"]
    row = osm.latest(site_repo, R, "osm_site_outlines")
    assert row["source_url"] == "https://overpass-api.de/api/interpreter"
    assert "failed first" not in row["notes"]


@pytest.mark.parametrize("bad", [
    lambda u, q: Resp(b"<html>busy</html>"),
    lambda u, q: Resp(b'{"elements": [], "remark": "runtime error: Query timed out"}'),
])
def test_non_json_or_runtime_error_remark_moves_to_the_next_endpoint(bad):
    good = b'{"elements": []}'
    url, data, failures = osm.ask(["https://a.example/api", "https://b.example/api"], "q",
                                  post=lambda u, q: bad(u, q) if "a.example" in u else Resp(good))
    assert url == "https://b.example/api" and data == good and len(failures) == 1


def test_network_error_moves_to_the_next_endpoint():
    import requests

    def post(u, q):
        if "a.example" in u:
            raise requests.ConnectionError("down")
        return Resp(b'{"elements": []}')
    url, _, failures = osm.ask(["https://a.example/api", "https://b.example/api"], "q", post)
    assert url == "https://b.example/api" and failures == ["a.example: ConnectionError"]


# ---------------------------------------------------------------- rule v3: OSM outline only
# (user, 2026-11-09). The walks are tested in test_walk_network.py and, through the stage and
# build-site, at the end of this file.

def _site_scale(coords):
    """A Polygon from (dx, dy) pairs in thousandths of a degree (~111 m) from Berlayar Rise."""
    ring = [[103.806 + x / 1000, 1.268 + y / 1000] for x, y in coords]
    return {"type": "Polygon", "coordinates": [ring + ring[:1]]}


U_SHAPE = [(0, 0), (3, 0), (3, 3), (2, 3), (2, 1), (1, 1), (1, 3), (0, 3)]


def _edge_m(shape, lon, lat):
    return geo.nearest_on_boundary(shape, lon, lat)[1]


def test_inside_point_is_inside_and_far_from_the_edges():
    square = _site_scale([(0, 0), (3, 0), (3, 3), (0, 3)])
    lon, lat = geo.inside_point(square, 1)
    assert geo.straight_m(lat, lon, 1.2695, 103.8075) < 1          # the middle, within 1 m
    u = _site_scale(U_SHAPE)
    c_lon, c_lat = geo.centroid(u)
    assert not geo.contains(u, c_lon, c_lat)                         # the centre is in the notch
    lon, lat = geo.inside_point(u, 1)
    assert geo.contains(u, lon, lat)
    assert _edge_m(u, lon, lat) > 55 - 1                             # half of a 111 m wide arm
    assert geo.inside_point(u, 1) == (lon, lat)                      # deterministic
    holed = _site_scale([(0, 0), (4, 0), (4, 4), (0, 4)])
    holed["coordinates"].append([[103.807, 1.269], [103.809, 1.269], [103.809, 1.271],
                                 [103.807, 1.271], [103.807, 1.269]])
    lon, lat = geo.inside_point(holed, 1)
    assert geo.contains(holed, lon, lat)                             # never in the hole
    multi = {"type": "MultiPolygon", "coordinates": [
        _site_scale([(0, 0), (1, 0), (1, 1), (0, 1)])["coordinates"],
        _site_scale([(5, 0), (8, 0), (8, 3), (5, 3)])["coordinates"]]}
    lon, lat = geo.inside_point(multi, 1)
    assert lon > 103.811                                             # in the larger part


def test_v3_point_is_the_outline_centre_or_else_the_inside_point():
    shape = osm.element_geometry({e["tags"]["name"]: e for e in elements()}["Berlayar Rise"])
    lat, lon, method, case = site_location.v3_point(shape, "way/1423013740", 1)
    assert (lat, lon) == site_location.centroid_point(shape) and method == "osm_outline_centroid"
    assert case == "v3: area-weighted centre of OSM outline way/1423013740"
    lat, lon, method, case = site_location.v3_point(_site_scale(U_SHAPE), "way/1", 1)
    assert method == "osm_outline_inside_point" and geo.contains(_site_scale(U_SHAPE), lon, lat)
    site_location.point_note(case)                                   # a valid point note
    from pipeline.derived import stage
    assert stage._basis({"location_method": method}) == "osm_outline_inside_point_v3"


def test_inside_point_tolerance_is_required_for_v3():
    assert site_location.inside_tolerance({"site_point_rule": {"inside_point_tolerance_m": 1}}) == 1
    for bad in (None, 0, -1, "1", True):
        with pytest.raises(site_location.LocateError, match="inside_point_tolerance_m"):
            site_location.inside_tolerance({"site_point_rule": {"inside_point_tolerance_m": bad}})


@pytest.fixture
def v3_repo(repo):
    """The June roster, with no exits or site locations yet (the real settings: rule v3)."""
    (repo / "data" / "processed" / R).mkdir(parents=True)
    write_csv(repo / "data" / "processed" / R / "projects.csv", list(ROSTER[0]), ROSTER)
    (repo / "data" / "curated").mkdir()
    write_csv(repo / "data" / "curated" / "site_locations.csv", SITE_COLS, [])
    return repo


def run_locate_v3(root, monkeypatch, post=None):
    real = osm.snapshot
    monkeypatch.setattr(osm, "snapshot", lambda *a, **k: real(*a, post=post or outline_post(), **k))
    return site_location.locate(root, R, say=lambda s: None)


def _curated(root):
    return {r["project_name"]: r for r in read_csv(root / "data/curated/site_locations.csv")[1]}


def _key_row(root, **fields):
    write_csv(root / "data/curated/site_locations.csv", SITE_COLS,
              [{**{c: "" for c in SITE_COLS}, "release": R, "project_name": "Berlayar Rise",
                **fields}])


def test_locate_v3_takes_every_point_from_its_outline(v3_repo, monkeypatch):
    assert run_locate_v3(v3_repo, monkeypatch) == 0
    rows = _curated(v3_repo)
    by_name = {e["tags"]["name"]: e for e in elements()}
    for n, r in rows.items():
        el = by_name[n]
        osm_id = f"{el['type']}/{el['id']}"
        lat, lon, method, case = site_location.v3_point(osm.element_geometry(el), osm_id, 1)
        assert (float(r["lat"]), float(r["lon"]), r["location_method"]) == (lat, lon, method)
        assert r["notes"] == f"Point: {case}." and r["osm_id"] == osm_id
    proposed = read_csv(v3_repo / "data/interim" / R / "site_location_proposed.csv")
    assert proposed[0] == site_location.PROPOSED_COLUMNS and len(proposed[1]) == 2
    checks = read_csv(v3_repo / "data/interim" / R / "site_location_checks.csv")[1]
    assert not [c for c in checks if "OneMap" in c["check"] + c["detail"]]
    assert all(c["ok"] == "pass" for c in checks)


def test_locate_v3_stops_when_a_site_has_no_outline(v3_repo, monkeypatch):
    data = json.loads((FIX / "osm_site_outlines_excerpt.json").read_bytes())
    data["elements"] = [e for e in data["elements"] if e["tags"]["name"] != "Berlayar Rise"]
    with pytest.raises(site_location.LocateError,
                       match="Berlayar Rise: no OSM outline: .*stopped, no point is invented"):
        run_locate_v3(v3_repo, monkeypatch, post=lambda u, q: Resp(json.dumps(data).encode()))
    assert _curated(v3_repo) == {}


def test_locate_v3_takes_the_inside_point_of_a_concave_outline(v3_repo, monkeypatch):
    data = json.loads((FIX / "osm_site_outlines_excerpt.json").read_bytes())
    el = next(e for e in data["elements"] if e["tags"]["name"] == "Berlayar Rise")
    u = _site_scale(U_SHAPE)["coordinates"][0]
    el["geometry"] = [{"lon": x, "lat": y} for x, y in u]
    assert run_locate_v3(v3_repo, monkeypatch,
                         post=lambda u_, q: Resp(json.dumps(data).encode())) == 0
    b = _curated(v3_repo)["Berlayar Rise"]
    assert b["location_method"] == "osm_outline_inside_point"
    assert geo.contains(_site_scale(U_SHAPE), float(b["lon"]), float(b["lat"]))


def test_locate_v3_keeps_a_same_name_outline_chosen_by_hand(v3_repo, monkeypatch):
    data = json.loads((FIX / "osm_site_outlines_excerpt.json").read_bytes())
    _, twin = _twin(data, "Berlayar Rise", 0.01)
    _key_row(v3_repo, osm_id=f"way/{twin['id']}")
    assert run_locate_v3(v3_repo, monkeypatch,
                         post=lambda u, q: Resp(json.dumps(data).encode())) == 0
    assert _curated(v3_repo)["Berlayar Rise"]["osm_id"] == f"way/{twin['id']}"
    checks = read_csv(v3_repo / "data/interim" / R / "site_location_checks.csv")[1]
    [c] = [c for c in checks if c["check"] == "outline chosen among same-name outlines"]
    assert c["detail"].endswith(f"way/{twin['id']}, the osm_id set in site_locations.csv")


def _outlines_or_roads(outlines, el):
    """Overpass stand-in: the outline data for the outline query; for a roads query, one
    'Test Road' along the first edge of `el` (so ~1.1 km from a twin 0.01 degrees east)."""
    road = {"type": "way", "id": 1, "tags": {"name": "Test Road", "highway": "residential"},
            "geometry": el["geometry"][:2]}
    return lambda u, q: Resp(json.dumps(
        {"elements": [road]} if '"highway"' in q else outlines).encode())


def test_locate_v3_lets_the_bounding_roads_choose_between_same_name_outlines(v3_repo,
                                                                            monkeypatch):
    data = json.loads((FIX / "osm_site_outlines_excerpt.json").read_bytes())
    el, _ = _twin(data, "Berlayar Rise", 0.01)
    _key_row(v3_repo, bounding_roads="Test Road")
    assert run_locate_v3(v3_repo, monkeypatch, post=_outlines_or_roads(data, el)) == 0
    assert _curated(v3_repo)["Berlayar Rise"]["osm_id"] == f"way/{el['id']}"
    checks = read_csv(v3_repo / "data/interim" / R / "site_location_checks.csv")[1]
    [c] = [c for c in checks if c["check"] == "outline chosen among same-name outlines"]
    assert "the only one all 1 bounding roads come within 50 m of" in c["detail"]
    assert [c["ok"] for c in checks if c["check"] == "bounding road Test Road"] == ["pass"]


@pytest.mark.parametrize("roads, why", [
    ("", "no bounding_roads keyed to choose by"),
    ("Test Road", "2 pass the bounding-road check"),     # the twin sits on the same road
])
def test_locate_v3_stops_when_nothing_chooses_between_same_name_outlines(v3_repo, monkeypatch,
                                                                         roads, why):
    data = json.loads((FIX / "osm_site_outlines_excerpt.json").read_bytes())
    el, _ = _twin(data, "Berlayar Rise", 0.0 if roads else 0.01)
    _key_row(v3_repo, bounding_roads=roads)
    with pytest.raises(site_location.LocateError, match=f"{why}; set osm_id in site_locations"):
        run_locate_v3(v3_repo, monkeypatch, post=_outlines_or_roads(data, el))
    assert _curated(v3_repo)["Berlayar Rise"]["lat"] == ""


def test_stage_checks_a_v3_point_against_its_outline(v3_repo, monkeypatch):
    import dataclasses

    from pipeline import catalogue
    from pipeline.config import load_settings
    from pipeline.derived import stage
    assert run_locate_v3(v3_repo, monkeypatch) == 0
    cat = dataclasses.replace(catalogue.load(REPO), settings=load_settings(v3_repo))
    projects = read_csv(v3_repo / "data/processed" / R / "projects.csv")[1]

    def point_checks():
        d = stage.Derived()
        out = stage._sites(v3_repo, R, projects, cat, d)
        return out, [c for c in d.checks if c.rule.endswith("point follows rule v3")]
    out, checks = point_checks()
    assert len(checks) == 2 and all(c.ok for c in checks)
    assert {s["basis"] for s in out} <= {"osm_outline_centroid_v3", "osm_outline_inside_point_v3"}
    path = v3_repo / "data/curated/site_locations.csv"
    cols, rows = read_csv(path)
    rows[0]["lat"] = str(float(rows[0]["lat"]) + 0.0001)            # ~11 m off its rule
    write_csv(path, cols, rows)
    _, checks = point_checks()
    assert [c.ok for c in checks].count(False) == 1
    rows[0]["location_method"] = "surveyed"                         # not a rule v3 method
    write_csv(path, cols, rows)
    _, checks = point_checks()
    assert any(not c.ok and "location_method surveyed" in c.detail for c in checks)


def test_stage_walks_over_the_osm_network(v3_repo, monkeypatch):
    """Rule v3 points and the OSM walks through the whole derived stage, on the tracked excerpts
    of the June walking-network and barrier snapshots (make_site_fixtures.py)."""
    import dataclasses

    from pipeline import catalogue
    from pipeline.config import load_settings
    from pipeline.derived import stage, walk_barriers, walk_network
    snapshot = osm.snapshot
    assert run_locate_v3(v3_repo, monkeypatch) == 0
    exits = v3_repo / "data" / "raw" / "datagovsg" / "mrt_station_exits.geojson"
    exits.parent.mkdir(parents=True)
    shutil.copy(FIX / "mrt_exits_excerpt.geojson", exits)
    manifest.append(v3_repo, [{**{f: "" for f in manifest.FIELDS},
                               "path": "data/raw/datagovsg/mrt_station_exits.geojson",
                               "sha256": manifest.sha256_file(exits),
                               "bytes": exits.stat().st_size,
                               "source_name": "mrt_station_exits", "retrieved_at": "2026-10-27"}])
    cat = dataclasses.replace(catalogue.load(REPO), settings=load_settings(v3_repo))
    tables = {"projects": read_csv(v3_repo / "data/processed" / R / "projects.csv")[1],
              "flat_types": [], "releases": [{"launch_date": "2026-06-24"}]}

    def walk_checks(d):
        return [c for c in d.checks if c.slot == "walk_to_mrt"]

    # no walking-network snapshot yet: a failed check that says what to run
    d = stage.build(v3_repo, R, cat, tables)
    assert [c.ok for c in walk_checks(d)] == [False]
    assert f"run walk-network {R}" in walk_checks(d)[0].detail

    def serve(name):
        body = (FIX / name).read_bytes()
        monkeypatch.setattr(osm, "snapshot",
                            lambda *a, **k: snapshot(*a, post=lambda u, q: Resp(body), **k))

    serve("osm_walk_network_excerpt.json")
    path = walk_network.fetch(v3_repo, R, say=lambda s: None)
    # no barrier snapshot yet: the walk check fails and says what to run
    d = stage.build(v3_repo, R, cat, tables)
    assert [c.ok for c in walk_checks(d)] == [False]
    assert f"run walk-barriers {R}" in walk_checks(d)[0].detail

    serve("osm_walk_barriers_excerpt.json")
    barrier_path = walk_barriers.fetch(v3_repo, R, say=lambda s: None)
    d = stage.build(v3_repo, R, cat, tables)
    assert all(c.ok for c in walk_checks(d))
    crossing = [c for c in walk_checks(d) if "no unbridged crossing" in c.rule]
    assert len(crossing) == 2 and {c.detail for c in crossing} == {"none"}
    assert d.walk_columns == walk_network.DETAIL_COLUMNS
    assert d.inputs[walk_network.SNAPSHOT] == path
    assert d.inputs[walk_barriers.SNAPSHOT] == barrier_path
    rows = {r["project_id"]: r for r in d.tables["walk_to_mrt"]}
    assert {r["station_name"] for r in rows.values()} == {"TELOK BLANGAH MRT STATION",
                                                          "MARYMOUNT MRT STATION"}
    for r in rows.values():
        assert r["route_source"] == walk_network.ROUTE_SOURCE
        assert r["source_ref"] == (f"data/raw/datagovsg/mrt_station_exits.geojson; {path}; "
                                   f"{barrier_path}")
        assert r["start_point_basis"] in {"osm_outline_centroid_v3", "osm_outline_inside_point_v3"}
    sites_ = {s["project_id"]: s for s in d.site_rows}
    for w in d.walk_detail:
        route = json.loads(w["route"])
        assert route[0] == [sites_[w["project_id"]]["lon"], sites_[w["project_id"]]["lat"]]
        assert w["walk_metres"] == rows[w["project_id"]]["walk_metres"]
        # timed at 80 m a minute (seconds come from the unrounded metres)
        assert abs(w["walk_seconds"] - w["walk_metres"] * 60 / 80) <= 1

    # ... and on to the site JSON: the synthetic release around the stage's own site and walk
    # tables, written as run writes them, with the v3 points confirmed
    from site_release import write_release

    from pipeline import build_site
    from pipeline.derived import inputs
    located = read_csv(v3_repo / "data/curated/site_locations.csv")
    write_release(v3_repo, R, ROSTER)
    write_csv(v3_repo / "data/curated/site_locations.csv", located[0],
              [{**r, "confirmed_by": "test", "confirmed_on": "2026-06-20"} for r in located[1]])
    dout = v3_repo / "data/processed/derived" / R
    for name in ("site_outlines", "walk_to_mrt"):
        assert name in stage.DERIVED_TABLES
        write_csv(dout / f"{name}.csv", cat.tables[name]["columns"], d.tables[name])
    interim = v3_repo / "data/interim" / R
    write_csv(interim / "walk_to_mrt_detail.csv", d.walk_columns, d.walk_detail)
    write_csv(interim / "derived_inputs.csv", inputs.INPUT_COLUMNS, d.input_rows)
    assert build_site.build(v3_repo, say=lambda s: None, smoke=False) == 0
    built = json.loads((v3_repo / "web/data" / f"{R}.json").read_text(encoding="utf-8"))
    exits_ = {(e["station_name"], e["exit_code"]): [e["lon"], e["lat"]]
              for e in json.loads((v3_repo / "web/data/mrt_exits.json").read_text(encoding="utf-8"))}
    detail = {w["project_id"]: w for w in d.walk_detail}
    assert len(built["projects"]) == 2
    for p_ in built["projects"]:
        pid, r, w = p_["project_id"], p_["walk_routes"], p_["walk_to_mrt"]
        route = json.loads(detail[pid]["route"])
        assert r["start_leg"]["coordinates"] == route[:2]
        assert r["network_route"]["coordinates"] == route[1:-1]
        assert r["end_leg"]["coordinates"][-1] == exits_[(w["station_name"], w["exit_code"])]
        # numbers, by walk_to_mrt's declared column types (panel gap G1, 2026-11-29)
        assert (w["walk_minutes"], w["walk_metres"]) == (int(rows[pid]["walk_minutes"]),
                                                         int(rows[pid]["walk_metres"]))
