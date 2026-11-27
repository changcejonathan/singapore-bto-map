"""Rebuild the site fixtures (block 5): real excerpts of the OSM snapshots and the MRT exits file
for two June 2026 sites (Berlayar Rise and Lakeview Cascadia), from their rule v3 points in
data/interim/2026-06/site_location_proposed.csv (`locate 2026-06`).

- 2026-06/osm_site_outlines_excerpt.json: their two elements from the June outline snapshot,
  verbatim.
- 2026-06/mrt_exits_excerpt.geojson: every exit within 2.5 km of either site point (more than
  any walk found, so the nearest-exit search sees the same candidates as the full file).
- 2026-06/osm_walk_network_excerpt.json: the ways of the newest June walking-network snapshot
  with a vertex within WALK_RADIUS_M of either site's rule v3 point, verbatim; and
  2026-06/osm_walk_barriers_excerpt.json, the elements of the June barrier snapshot whose
  bounds overlap that radius. The script checks that the excerpts give both sites the same
  walk (start leg and crossings included) as the full snapshots.
- 2026-06/resale_excerpt.csv: real data.gov.sg resale rows for two town x flat type pairs.

All are tracked (OSM: ODbL; data.gov.sg: Singapore Open Data Licence); rerunning rewrites them
unchanged while their sources are unchanged. The OneMap fixtures this script also wrote went
with the OneMap client (osm-walks step 5).

    python tests/fixtures/make_site_fixtures.py
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from pipeline import geo  # noqa: E402
from pipeline.clients import osm  # noqa: E402
from pipeline.config import load_settings  # noqa: E402
from pipeline.derived import site_location, walk_barriers, walk_network  # noqa: E402
from pipeline.sources import read_csv  # noqa: E402

R = "2026-06"
WALK_RADIUS_M = 700
NAMES = ["Berlayar Rise", "Lakeview Cascadia"]
OUT = HERE / R


def proposed_sites():
    """The two sites from `locate`'s proposals: point, outline, osm_id, snapshot."""
    path = ROOT / "data" / "interim" / R / "site_location_proposed.csv"
    return [{**r, "lat": float(r["lat"]), "lon": float(r["lon"]),
             "outline": json.loads(r["outline"])}
            for r in read_csv(path)[1] if r["project_name"] in NAMES]


def main():
    sites_ = proposed_sites()
    snap = sites_[0]["osm_snapshot"]
    data = json.loads((ROOT / snap).read_bytes())
    ids = {s["osm_id"] for s in sites_}
    data["elements"] = [e for e in data["elements"] if f"{e['type']}/{e['id']}" in ids]
    OUT.mkdir(exist_ok=True)
    # newline="\n": LF on Windows too, as committed (the tests read the bytes)
    (OUT / "osm_site_outlines_excerpt.json").write_text(json.dumps(data, indent=1),
                                                        encoding="utf-8", newline="\n")

    exits = json.loads((ROOT / "data/raw/datagovsg/mrt_station_exits.geojson").read_text(
        encoding="utf-8"))
    exits["features"] = [f for f in exits["features"] if any(
        geo.straight_m(s["lat"], s["lon"], f["geometry"]["coordinates"][1],
                       f["geometry"]["coordinates"][0]) <= 2500 for s in sites_)]
    (OUT / "mrt_exits_excerpt.geojson").write_text(json.dumps(exits), encoding="utf-8")
    walk_network_excerpt(sites_, exits)
    print(f"{len(data['elements'])} OSM elements, {len(exits['features'])} exits")

    # resale: every 2025-06 to 2026-05 sale of Woodlands 3 ROOM and Bishan 4 ROOM, verbatim
    import pandas as pd
    d = pd.read_csv(ROOT / "data/raw/datagovsg/resale_prices_2017_onwards.csv", dtype=str)
    keep = d[d.month.between("2025-06", "2026-05")
             & (((d.town == "WOODLANDS") & (d.flat_type == "3 ROOM"))
                | ((d.town == "BISHAN") & (d.flat_type == "4 ROOM")))]
    keep.to_csv(OUT / "resale_excerpt.csv", index=False, lineterminator="\n")
    print(f"{len(keep)} resale rows")


def walk_network_excerpt(sites_, exits_geojson):
    """The walking-network excerpt, checked against the full snapshot."""
    settings = load_settings(ROOT)
    cfg = walk_network.network_settings(settings)
    tol = site_location.inside_tolerance(settings)
    full = osm.load(ROOT, osm.latest(ROOT, R, walk_network.SNAPSHOT)["path"])
    starts = []
    for s in sites_:
        lat, lon, _, _ = site_location.v3_point(s["outline"], s["osm_id"], tol)
        starts.append((s, lat, lon))
    keep = [e for e in full["elements"] if e["type"] == "way" and any(
        geo.straight_m(lat, lon, p["lat"], p["lon"]) <= WALK_RADIUS_M
        for _, lat, lon in starts for p in e["geometry"])]
    excerpt = {**full, "elements": keep}
    exits = [{"station": f["properties"]["STATION_NA"], "exit": f["properties"]["EXIT_CODE"],
              "lon": f["geometry"]["coordinates"][0], "lat": f["geometry"]["coordinates"][1]}
             for f in exits_geojson["features"]
             if f["properties"]["STATION_NA"].endswith("MRT STATION")]
    # barriers: every element whose bounds overlap the square of WALK_RADIUS_M round a start
    # (bounds, not vertices: a long straight canal can pass with both ends far off)
    bfull = osm.load(ROOT, osm.latest(ROOT, R, walk_barriers.SNAPSHOT)["path"])
    pad = math.degrees(WALK_RADIUS_M / geo.EARTH_M)
    squares = [(lat - pad, lon - pad * 1.01, lat + pad, lon + pad * 1.01) for _, lat, lon in starts]
    bkeep = [e for e in bfull["elements"] if any(
        e["bounds"]["minlat"] <= n and e["bounds"]["maxlat"] >= s_ and e["bounds"]["minlon"] <= e_
        and e["bounds"]["maxlon"] >= w for s_, w, n, e_ in squares)]
    bexcerpt = {**bfull, "elements": bkeep}
    for s, lat, lon in starts:
        box = geo.bbox(s["outline"], cfg["snapshot_pad_m"])
        a = walk_network.nearest_walk(full, lat, lon, box, exits, cfg,
                                      walk_barriers.barrier_lines(bfull))
        b = walk_network.nearest_walk(excerpt, lat, lon, box, exits, cfg,
                                      walk_barriers.barrier_lines(bexcerpt))
        if a != b:
            raise SystemExit(f"{s['project_name']}: the excerpts' walk differs from the full "
                             f"snapshots'; widen WALK_RADIUS_M")
    (OUT / "osm_walk_network_excerpt.json").write_text(
        json.dumps(excerpt, separators=(",", ":")), encoding="utf-8", newline="\n")
    (OUT / "osm_walk_barriers_excerpt.json").write_text(
        json.dumps(bexcerpt, separators=(",", ":")), encoding="utf-8", newline="\n")
    print(f"{len(keep)} walking-network ways and {len(bkeep)} barrier elements within "
          f"{WALK_RADIUS_M} m (same walks as the full snapshots)")


if __name__ == "__main__":
    main()
