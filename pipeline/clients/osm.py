"""OpenStreetMap (Overpass) snapshots for site outlines and bounding roads.

Outlines can disappear from OSM once a site is built, so every Overpass response is a raw
snapshot (block 5, user 2026-11-06): data/raw/osm/<release>/<name>_<YYYY-MM-DDTHHMM>.json,
the response bytes exactly as returned, with the query beside it as .overpassql. Both get a
manifest row. The derived stages read only these snapshots, never the live API, and record
which snapshot they used.

Endpoints come from settings.yaml overpass_endpoints and are tried in order (user,
2026-11-06); the one that answered is each snapshot's manifest source_url, and its notes say
which host answered and which failed first.

OSM data is (c) OpenStreetMap contributors, ODbL: attribution is required wherever it's shown.
"""
import json
from datetime import datetime
from pathlib import PurePosixPath
from urllib.parse import urlparse

import requests

from pipeline import manifest
from pipeline.acquire import rel, snapshot_filename

HEADERS = {"User-Agent": "bto_visualiser pipeline"}
PUBLISHER = "OpenStreetMap contributors"
LICENCE_NOTE = "(c) OpenStreetMap contributors, ODbL"
# Singapore, as the site_location lat/lon ranges in slots.yaml: (south, west, north, east)
SG_BBOX = (1.15, 103.6, 1.48, 104.1)


class OSMError(Exception):
    pass


def osm_dir(root, release):
    return root / "data" / "raw" / "osm" / release


def _quote(s):
    if '"' in s or "\\" in s:
        raise OSMError(f"name with a quote or backslash isn't supported in a query: {s!r}")
    return s


def bbox_text(b):
    return ",".join(f"{v:.6f}" for v in b)


def outline_query(names):
    """Every way or relation tagged landuse=construction whose name equals one of `names`."""
    box = bbox_text(SG_BBOX)
    parts = "".join(f'way["landuse"="construction"]["name"="{_quote(n)}"]({box});'
                    f'relation["landuse"="construction"]["name"="{_quote(n)}"]({box});'
                    for n in names)
    return f"[out:json][timeout:120];({parts});out tags geom;"


def roads_query(requests_):
    """[(road name, bbox)] -> every highway way with that exact name inside the bbox."""
    parts = "".join(f'way["highway"]["name"="{_quote(n)}"]({bbox_text(b)});' for n, b in requests_)
    return f"[out:json][timeout:120];({parts});out tags geom;"


def latest(root, release, name):
    """The newest manifest row of snapshot `name` (.json) for the release, or None."""
    prefix = rel(root, osm_dir(root, release)) + "/"
    rows = [r for r in manifest.read(root) if r["source_name"] == name
            and r["path"].startswith(prefix) and r["path"].endswith(".json")]
    return max(rows, key=lambda r: r["retrieved_at"]) if rows else None


def load(root, path):
    """The parsed response of a snapshot, after checking its sha256 against the manifest."""
    row = next((r for r in manifest.read(root) if r["path"] == path), None)
    if row is None:
        raise OSMError(f"{path} has no manifest row")
    manifest.verify(root, [row])
    return json.loads((root / path).read_bytes())


def endpoints(root):
    """settings.yaml overpass_endpoints, in order."""
    from pipeline.config import load_settings
    eps = load_settings(root).get("overpass_endpoints") or []
    if not eps:
        raise OSMError("settings.yaml overpass_endpoints is empty")
    return eps


def _post(url, query):
    return requests.post(url, data={"data": query}, timeout=180, headers=HEADERS)


def ask(urls, query, post=None):
    """(url that answered, response bytes, [failures]). Each endpoint is tried once, in order;
    the next is tried on a network error, an HTTP error, a non-JSON body, or a JSON body whose
    `remark` reports a runtime error (Overpass sends 200 with a partial result then). All
    failing raises OSMError naming each."""
    post = post or _post
    failures = []
    for url in urls:
        host = urlparse(url).netloc
        try:
            resp = post(url, query)
        except requests.RequestException as e:
            failures.append(f"{host}: {type(e).__name__}")
            continue
        if resp.status_code != 200:
            failures.append(f"{host}: HTTP {resp.status_code}")
            continue
        try:
            body = json.loads(resp.content)
        except ValueError:
            failures.append(f"{host}: not JSON")
            continue
        remark = body.get("remark", "") if isinstance(body, dict) else ""
        if "error" in remark.lower():
            failures.append(f"{host}: remark {remark[:120]!r}")
            continue
        return url, resp.content, failures
    raise OSMError("every Overpass endpoint failed: " + "; ".join(failures))


def snapshot(root, release, name, query, now=None, post=None, urls=None, note=""):
    """Run `query` on the Overpass endpoints in order (settings.yaml overpass_endpoints) and
    save the first good response and the query as snapshots. Returns the response's manifest
    row, whose source_url is the endpoint that answered. Nothing is saved if all fail. `note`
    (e.g. which snapshot this supersedes) goes into both rows' notes."""
    try:
        url, data, failures = ask(urls or endpoints(root), query, post)
    except OSMError as e:
        raise OSMError(f"{name}: {e}; nothing saved")
    when = now or datetime.now().replace(second=0, microsecond=0)
    folder = osm_dir(root, release)
    files = [(folder / snapshot_filename(name, when, "json"), data),
             (folder / snapshot_filename(name, when, "overpassql"), query.encode("utf-8"))]
    clash = [rel(root, p) for p, _ in files if p.exists()]
    if clash:
        raise OSMError(f"already exists, not overwritten: {clash}")
    manifest.verify(root, [r for r in manifest.read(root)
                           if r["path"].startswith(rel(root, folder) + "/")])
    folder.mkdir(parents=True, exist_ok=True)
    saved = []
    for path, content in files:
        with open(path, "xb") as f:
            f.write(content)
        kind = "Overpass response" if path.suffix == ".json" else "Overpass query"
        entry = {"path": rel(root, path), "sha256": manifest.sha256_bytes(content),
                 "bytes": len(content), "release": release, "source_name": name,
                 "publisher": PUBLISHER, "document": "", "source_url": url,
                 "retrieved_at": when.isoformat(timespec="seconds"),
                 "retrieved_at_basis": "fetch",
                 "notes": "; ".join([kind, f"answered by {urlparse(url).netloc}"]
                                    + ([f"failed first: {', '.join(failures)}"] if failures else [])
                                    + ([note] if note else []) + [LICENCE_NOTE])}
        manifest.append(root, [entry])
        saved.append(entry)
    return saved[0]


def query_of(root, json_path):
    """The .overpassql text saved beside a response snapshot."""
    return (root / PurePosixPath(json_path).with_suffix(".overpassql")).read_text(encoding="utf-8")


def element_geometry(element):
    """GeoJSON Polygon / MultiPolygon of an `out geom` way or multipolygon relation."""
    from pipeline import geo
    if element["type"] == "way":
        ring = [[p["lon"], p["lat"]] for p in element["geometry"]]
        if ring[0] != ring[-1]:
            raise OSMError(f"way {element['id']} is not closed")
        return {"type": "Polygon", "coordinates": [ring]}
    if element["type"] != "relation":
        raise OSMError(f"unexpected element type {element['type']}")
    if element.get("tags", {}).get("type") != "multipolygon":
        raise OSMError(f"relation {element['id']} is not a multipolygon")
    by_role = {"outer": [], "inner": []}
    for m in element["members"]:
        if m["type"] == "way" and m.get("role") in by_role:
            by_role[m["role"]].append([[p["lon"], p["lat"]] for p in m["geometry"]])
    try:
        outers, inners = geo.join_ways(by_role["outer"]), geo.join_ways(by_role["inner"])
    except geo.RingError as e:
        raise OSMError(f"relation {element['id']}: {e}")
    if not outers:
        raise OSMError(f"relation {element['id']} has no outer ring")
    polys = [[o] for o in outers]
    for h in inners:
        owner = [p for p in polys if geo.ring_contains(p[0], *h[0])]
        if len(owner) != 1:
            raise OSMError(f"relation {element['id']}: an inner ring lies in {len(owner)} outers")
        owner[0].append(h)
    if len(polys) == 1:
        return {"type": "Polygon", "coordinates": polys[0]}
    return {"type": "MultiPolygon", "coordinates": polys}
