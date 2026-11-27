"""Small geometry helpers on [lon, lat] coordinates (site scale, Singapore).

Distances use a local equirectangular projection, accurate to well under 1% over the few
kilometres these checks span (ported from the PoC's walk_to_mrt.py and site_polygons.py).
Outlines are GeoJSON geometries: Polygon (outer ring, then holes) or MultiPolygon.
"""
import heapq
import math

EARTH_M = 6371000


def straight_m(lat1, lon1, lat2, lon2):
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    return EARTH_M * math.hypot(x, math.radians(lat2 - lat1))


def polygons(geometry):
    """[[outer, *holes], ...] for a Polygon or MultiPolygon."""
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return geometry["coordinates"]
    raise ValueError(f"not a polygon geometry: {geometry['type']}")


def rings(geometry):
    return [ring for poly in polygons(geometry) for ring in poly]


def ring_contains(ring, lon, lat):
    """Ray casting on a closed [lon, lat] ring."""
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def contains(geometry, lon, lat):
    """Inside any polygon's outer ring and none of its holes (user, block 5: a point inside
    any ring of a MultiPolygon passes)."""
    return any(ring_contains(poly[0], lon, lat)
               and not any(ring_contains(h, lon, lat) for h in poly[1:])
               for poly in polygons(geometry))


def _xy(lon, lat, lat0):
    return (math.radians(lon) * EARTH_M * math.cos(lat0), math.radians(lat) * EARTH_M)


def _point_segment(p, a, b):
    """(distance, t) from point p to segment ab, all (x, y) in metres."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy), t


def _segments_cross(a, b, c, d):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0) and 0 not in (o1, o2, o3, o4)


def nearest_on_boundary(geometry, lon, lat):
    """([lon, lat], metres): the point on any ring's edge nearest (lon, lat)."""
    lat0 = math.radians(lat)
    p = _xy(lon, lat, lat0)
    best = None
    for ring in rings(geometry):
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            d, t = _point_segment(p, _xy(x1, y1, lat0), _xy(x2, y2, lat0))
            if best is None or d < best[1]:
                best = ([x1 + t * (x2 - x1), y1 + t * (y2 - y1)], d)
    return best


def line_to_boundary_m(geometry, lines):
    """Shortest distance in metres between any ring edge of `geometry` and any of `lines`
    (each a [[lon, lat], ...] polyline); 0 where they cross."""
    lat0 = math.radians(rings(geometry)[0][0][1])
    edges = [(_xy(*a, lat0), _xy(*b, lat0)) for ring in rings(geometry)
             for a, b in zip(ring, ring[1:])]
    segs = [(_xy(*a, lat0), _xy(*b, lat0)) for line in lines for a, b in zip(line, line[1:])]
    best = math.inf
    for a, b in edges:
        for c, d in segs:
            if _segments_cross(a, b, c, d):
                return 0.0
            best = min(best, _point_segment(a, c, d)[0], _point_segment(b, c, d)[0],
                       _point_segment(c, a, b)[0], _point_segment(d, a, b)[0])
    return best


def area_m2(ring):
    lat0 = math.radians(sum(p[1] for p in ring) / len(ring))
    xy = [_xy(x, y, lat0) for x, y in ring]
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(xy, xy[1:] + xy[:1]))) / 2


def centroid(geometry):
    """(lon, lat): the area-weighted centroid of a Polygon or MultiPolygon (holes subtracted;
    every ring of a MultiPolygon weighted by its area), by the shoelace formula on lon/lat.
    Over a site-sized area the equirectangular scaling is linear, so this equals the centroid
    in metres. It can lie outside a concave outline: the caller checks. Coordinates are taken
    relative to the first vertex: the cross products of raw lon/lat (~103.8) lose about 4 cm,
    enough to change the 6th decimal."""
    ox, oy = polygons(geometry)[0][0][0]
    sx = sy = sa = 0.0
    for poly in polygons(geometry):
        for i, ring in enumerate(poly):
            pts = [(x - ox, y - oy) for x, y in (ring[:-1] if ring[0] == ring[-1] else ring)]
            a = cx = cy = 0.0
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                cross = x1 * y2 - x2 * y1
                a += cross
                cx += (x1 + x2) * cross
                cy += (y1 + y2) * cross
            a /= 2
            if a == 0:
                continue
            # outer rings add, holes subtract, whatever their winding
            sign = 1 if i == 0 else -1
            w = sign * abs(a)
            sx += w * cx / (6 * a)
            sy += w * cy / (6 * a)
            sa += w
    if sa == 0:
        raise ValueError("outline has no area")
    return ox + sx / sa, oy + sy / sa


def _signed_distance(px, py, poly):
    """Distance in metres from (px, py) to the nearest edge of `poly` ([outer, *holes] in
    metres), positive inside it and negative outside (even-odd rule, so holes are outside)."""
    inside, best = False, math.inf
    for ring in poly:
        for a, b in zip(ring, ring[1:] + ring[:1]):
            if (a[1] > py) != (b[1] > py) and px < a[0] + (py - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
                inside = not inside
            best = min(best, _point_segment((px, py), a, b)[0])
    return best if inside else -best


def _polylabel(poly, tolerance_m):
    """((x, y), distance): the pole of inaccessibility of one polygon in metres, by the
    polylabel method (Mapbox, 2016): square cells searched best-first by the most distance
    they could still hold, until no cell can beat the best point by more than tolerance_m.
    Ties are broken by the order cells were made in, so the result is deterministic."""
    xs, ys = [p[0] for p in poly[0]], [p[1] for p in poly[0]]
    minx, miny, maxx, maxy = min(xs), min(ys), max(xs), max(ys)
    size = min(maxx - minx, maxy - miny)
    if size == 0:
        return (minx, miny), 0.0
    heap, count = [], 0

    def push(x, y, h):
        nonlocal count
        d = _signed_distance(x, y, poly)
        heapq.heappush(heap, (-(d + h * math.sqrt(2)), count, x, y, h, d))
        count += 1

    x = minx
    while x < maxx:
        y = miny
        while y < maxy:
            push(x + size / 2, y + size / 2, size / 2)
            y += size
        x += size
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    best = ((cx, cy), _signed_distance(cx, cy, poly))
    while heap:
        neg_max, _, x, y, h, d = heapq.heappop(heap)
        if d > best[1]:
            best = ((x, y), d)
        if -neg_max - best[1] <= tolerance_m:
            continue
        h /= 2
        for dx, dy in ((-h, -h), (h, -h), (-h, h), (h, h)):
            push(x + dx, y + dy, h)
    return best


def inside_point(geometry, tolerance_m):
    """(lon, lat): the point inside a Polygon or MultiPolygon farthest from its edges (its pole
    of inaccessibility), to within tolerance_m metres; for a MultiPolygon, the best over all its
    polygons. Unlike the centroid it is always inside the outline, holes included."""
    lat0 = math.radians(rings(geometry)[0][0][1])
    best = None
    for poly in polygons(geometry):
        found = _polylabel([[_xy(x, y, lat0) for x, y in ring] for ring in poly], tolerance_m)
        if best is None or found[1] > best[1]:
            best = found
    (x, y), _ = best
    return math.degrees(x / (EARTH_M * math.cos(lat0))), math.degrees(y / EARTH_M)


def bbox(geometry, pad_m=0):
    """(south, west, north, east) of every ring, padded by pad_m metres."""
    pts = [p for ring in rings(geometry) for p in ring]
    s, n = min(p[1] for p in pts), max(p[1] for p in pts)
    w, e = min(p[0] for p in pts), max(p[0] for p in pts)
    dlat = math.degrees(pad_m / EARTH_M)
    dlon = dlat / math.cos(math.radians((s + n) / 2))
    return s - dlat, w - dlon, n + dlat, e + dlon


class RingError(Exception):
    pass


def join_ways(ways):
    """Closed rings from way geometries ([[lon, lat], ...] each), joined end to end, as an
    OSM multipolygon relation's outer or inner members are. An unclosable set raises."""
    pending = [list(w) for w in ways if len(w) >= 2]
    out = []
    while pending:
        ring = pending.pop(0)
        while ring[0] != ring[-1]:
            for i, w in enumerate(pending):
                if w[0] == ring[-1]:
                    ring += w[1:]
                elif w[-1] == ring[-1]:
                    ring += w[::-1][1:]
                else:
                    continue
                pending.pop(i)
                break
            else:
                raise RingError(f"ring does not close: ends at {ring[-1]}, {len(pending)} ways left")
        out.append(ring)
    return out
