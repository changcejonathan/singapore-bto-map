"""Walks crossing expressways or water (pipeline/derived/walk_barriers.py), on made-up lines."""
import math

import pytest

from pipeline.derived import walk_barriers as wb
from pipeline.derived.walk_to_mrt import WalkError

LAT0, LON0 = 1.35, 103.8
M = 6371000 * math.pi / 180


def ll(x, y):
    return [LON0 + x / (M * math.cos(math.radians(LAT0))), LAT0 + y / M]


def seg(x1, y1, x2, y2, way=7):
    return ll(x1, y1) + ll(x2, y2) + [way]


MOTORWAY = ([ll(-100, 50), ll(100, 50)], {"highway": "motorway", "name": "PIE"}, "way/1")
CANAL = ([ll(-100, 50), ll(100, 50)], {"waterway": "canal"}, "way/2")
WALK = [seg(0, 0, 0, 100)]          # crosses y = 50


def test_an_at_grade_crossing_of_an_expressway_is_reported():
    found = wb.crossings(WALK, [MOTORWAY], {7: {"highway": "footway"}})
    assert len(found) == 1
    f = found[0]
    assert (f["barrier"], f["barrier_id"], f["on"]) == ("expressway PIE", "way/1", "way/7")
    assert (f["lon"], f["lat"]) == pytest.approx(ll(0, 50), abs=1e-6)


@pytest.mark.parametrize("walk_tags,barrier_tags", [
    ({"highway": "footway", "bridge": "yes"}, {}),
    ({"highway": "footway", "tunnel": "yes"}, {}),
    ({"highway": "footway", "layer": "1"}, {}),
    ({"highway": "footway"}, {"bridge": "viaduct"}),
    ({"highway": "footway"}, {"tunnel": "yes"}),
])
def test_mapped_bridges_tunnels_and_layers_pass(walk_tags, barrier_tags):
    line, tags, bid = MOTORWAY
    assert wb.crossings(WALK, [(line, {**tags, **barrier_tags}, bid)], {7: walk_tags}) == []


def test_a_culvert_passes_and_an_open_canal_does_not():
    line, tags, bid = CANAL
    assert wb.crossings(WALK, [(line, {**tags, "tunnel": "culvert"}, bid)], {7: {}}) == []
    assert len(wb.crossings(WALK, [CANAL], {7: {}})) == 1


def test_a_straight_gap_leg_passes_only_under_a_mapped_viaduct():
    gap = [seg(0, 0, 0, 100, way=None)]
    assert wb.crossings(gap, [CANAL], {})[0]["on"] == "straight gap leg"
    line, tags, bid = MOTORWAY
    assert wb.crossings(gap, [(line, {**tags, "bridge": "yes"}, bid)], {}) == []


def test_a_long_barrier_segment_with_both_ends_far_away_is_still_found():
    long_canal = ([ll(-5000, 50), ll(5000, 50)], {"waterway": "canal"}, "way/5")
    assert len(wb.crossings(WALK, [long_canal], {7: {}})) == 1


def test_lines_that_only_touch_or_lie_elsewhere_are_not_crossings():
    touching = ([ll(-100, 100), ll(100, 100)], {"waterway": "drain"}, "way/3")
    far = ([ll(-100, 5000), ll(100, 5000)], {"waterway": "river"}, "way/4")
    assert wb.crossings(WALK, [touching, far], {7: {}}) == []


def test_relation_members_carry_the_relations_tags():
    data = {"elements": [{"type": "relation", "id": 9, "tags": {"natural": "water", "name": "Pond"},
                          "members": [{"type": "way", "role": "outer",
                                       "geometry": [{"lon": x, "lat": y} for x, y in
                                                    (ll(-100, 50), ll(100, 50))]}]}]}
    lines = wb.barrier_lines(data)
    assert [(t["name"], b) for _, t, b in lines] == [("Pond", "relation/9")]
    assert wb.crossings(WALK, lines, {7: {}})[0]["barrier"] == "water Pond"


def test_query_asks_ways_and_relations_for_every_filter_and_box():
    sq = {"type": "Polygon", "coordinates": [[ll(0, 0), ll(50, 0), ll(0, 50), ll(0, 0)]]}
    cfg = {"snapshot_pad_m": 2500, "barriers": ['["natural"="water"]', '["waterway"]']}
    q = wb.barrier_query({"A": sq, "B": sq}, cfg)
    assert q.count('way["natural"="water"](') == 2 and q.count('relation["waterway"](') == 2
    with pytest.raises(WalkError):
        wb.barrier_filters({"barriers": []})
