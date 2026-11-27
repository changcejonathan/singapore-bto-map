"""Shared parts of the walk to the nearest MRT station exit (the walk itself is
pipeline/derived/walk_network.py, over the release's OSM walking network).

- Candidates: exits in the mrt_station_exits snapshot whose station name ends in
  "MRT STATION" (LRT-only exits are left out; the spec asks for MRT).
- Start: the site point (user, 2026-11-06; settings.yaml walk_to_mrt.start: point).

The OneMap router this module held until osm-walks step 5 was removed with the OneMap client
(OneMap's terms bar publishing its routes; user, 2026-11-09).
"""
import json

from pipeline.derived import inputs

STARTS = {"point": "site_point"}


class WalkError(Exception):
    pass


def load_exits(root, release):
    path, _ = inputs.resolve(root, release, "mrt_station_exits")
    features = json.loads((root / path).read_text(encoding="utf-8"))["features"]
    exits = [{"station": f["properties"]["STATION_NA"], "exit": f["properties"]["EXIT_CODE"],
              "lon": f["geometry"]["coordinates"][0], "lat": f["geometry"]["coordinates"][1]}
             for f in features if f["properties"]["STATION_NA"].endswith("MRT STATION")]
    return path, exits
