"""The check map: every site point, outline ring, bounding road and walking route of one
release, for review in a browser. Written to data/interim/<release>/check_map.html.

A review tool, not the product page: it loads Leaflet and OneMap's Grey tiles live (the
basemap only, as on the page), as the PoC check map did. Inputs:
data/interim/<release>/site_location_proposed.csv and site_location_checks.csv (from `locate`),
the bounding-roads OSM snapshot named in the checks, and the walk_to_mrt detail `run` wrote,
when present. The step 3 validation layer against OneMap's routes was removed with the OneMap
client (osm-walks step 5).
"""
import json

from pipeline import sites
from pipeline.clients import osm
from pipeline.config import load_settings
from pipeline.derived import site_location
from pipeline.sources import read_csv


def _routes(folder, flag_m):
    """The walks `run` chose (walk_to_mrt_detail.csv). A start gap above flag_m is flagged for
    review (user, 2026-11-06)."""
    path = folder / "walk_to_mrt_detail.csv"
    if not path.exists():
        return []
    return [{**r, "route": json.loads(r["route"]),
             "flag": int(r["start_gap_m"]) > flag_m,
             "road_crossings": json.loads(r.get("road_crossings") or "[]"),
             "barrier_crossings": json.loads(r.get("barrier_crossings") or "[]")}
            for r in read_csv(path)[1]]


def _roads(root, release, folder):
    row = osm.latest(root, release, site_location.ROADS_SNAPSHOT)
    if not row:
        return []
    data = osm.load(root, row["path"])
    keyed = {r["project_name"]: sites.bounding_roads(r["bounding_roads"])
             for r in read_csv(site_location.curated_path(root))[1] if r["release"] == release}
    names = {n for roads in keyed.values() for n in roads}
    return [{"name": e["tags"]["name"], "line": [[p["lat"], p["lon"]] for p in e["geometry"]]}
            for e in data["elements"] if e["type"] == "way" and e["tags"].get("name") in names]


def build(root, release, say=print):
    folder = root / "data" / "interim" / release
    proposed = read_csv(folder / "site_location_proposed.csv")[1]
    checks = read_csv(folder / "site_location_checks.csv")[1]
    sites_ = [{"id": r["project_id"], "name": r["project_name"],
               "lat": float(r["lat"]), "lon": float(r["lon"]), "osm_id": r["osm_id"],
               "area_ha": r["area_ha"], "case": r["point_case"],
               "outline": json.loads(r["outline"]),
               "checks": [{"check": c["check"], "ok": c["ok"], "detail": c["detail"]}
                          for c in checks if c["project_name"] == r["project_name"]]}
              for r in proposed]
    flag_m = load_settings(root)["walk_to_mrt"]["flag_start_gap_m"]
    data = {"release": release, "sites": sites_, "routes": _routes(folder, flag_m),
            "roads": _roads(root, release, folder), "flag_m": flag_m}
    out = folder / "check_map.html"
    out.write_text(TEMPLATE.replace("__DATA__", json.dumps(data)).replace("__RELEASE__", release),
                   encoding="utf-8")
    say(f"  wrote {out.relative_to(root).as_posix()} ({len(sites_)} sites, "
        f"{len(data['routes'])} routes, {len(data['roads'])} road ways)")
    return out


TEMPLATE = r"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Site Check Map __RELEASE__</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
:root { --surface:#fcfcfb; --plane:#f9f9f7; --ink:#0b0b0b; --ink-2:#52514e; --muted:#898781;
  --hairline:#e1e0d9; --site:#03528e; --point:#0b0b0b; --edge:#8f1cc9; --road:#c2410c;
  --fail:#b42318; --pass:#1f7a4d; --shadow:0 1px 2px rgba(0,0,0,.06),0 4px 16px rgba(0,0,0,.08); }
* { box-sizing:border-box; }
html,body { height:100%; margin:0; background:var(--plane); color:var(--ink);
  font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }
#map { position:absolute; inset:0; }
#side { position:absolute; z-index:1000; top:16px; left:16px; width:340px; max-height:calc(100% - 32px);
  overflow:auto; background:var(--surface); border-radius:12px; box-shadow:var(--shadow); padding:14px 16px; }
h1 { font-size:16px; margin:0 0 4px; } .sub { color:var(--ink-2); font-size:13px; margin:0 0 10px; }
.key { display:grid; gap:4px; font-size:12px; color:var(--ink-2); margin-bottom:10px; }
.key span { display:inline-block; width:18px; height:0; border-top:3px solid; vertical-align:middle; margin-right:6px; }
.site { border-top:1px solid var(--hairline); padding:8px 0; cursor:pointer; }
.site h2 { font-size:14px; margin:0; } .site .m { font-size:12px; color:var(--ink-2); }
.site ul { margin:4px 0 0; padding-left:16px; font-size:12px; }
.ok { color:var(--pass); } .bad { color:var(--fail); font-weight:600; } .exc { color:var(--road); }
.walk { font-size:12px; margin-top:4px; }
@media (max-width:640px) { #side { left:16px; right:16px; width:auto; top:auto; bottom:16px; max-height:45%; } }
</style></head><body>
<div id="map"></div>
<aside id="side">
  <h1>Site check map, __RELEASE__</h1>
  <p class="sub" id="sub"></p>
  <div class="key">
    <div><span style="border-color:var(--site)"></span>OSM outline (every ring)</div>
    <div><span style="border-color:var(--road);border-top-style:dashed"></span>OSM bounding road</div>
    <div><span style="border-color:var(--point);border-top-style:dotted"></span>Walk from site point</div>
    <div><span style="border-color:var(--fail)"></span>Red ring: unmarked road crossing the walk relies on</div>
  </div>
  <div id="list"></div>
</aside>
<script>
const D = __DATA__;
document.getElementById('sub').textContent = 'Click a site to zoom. Outlines and points from ' +
  'OpenStreetMap; walks over the OpenStreetMap walking network.';
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const map = L.map('map', { zoomControl:false });
L.control.zoom({ position:'bottomright' }).addTo(map);
L.tileLayer('https://www.onemap.gov.sg/maps/tiles/Grey/{z}/{x}/{y}.png', { minZoom:11, maxZoom:19,
  attribution:'<img src="https://www.onemap.gov.sg/web-assets/images/logo/om_logo.png" style="height:16px;width:16px;vertical-align:middle"> <a href="https://www.onemap.gov.sg/">OneMap</a> &copy; Singapore Land Authority | Outlines and roads &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' }).addTo(map);
map.fitBounds(D.sites.map(s => [s.lat, s.lon]), { paddingTopLeft:[380, 40], paddingBottomRight:[40, 40] });
for (const r of D.roads) L.polyline(r.line, { color:css('--road'), weight:3, dashArray:'6 5' })
  .bindTooltip(r.name).addTo(map);
const bounds = {};
for (const s of D.sites) {
  const g = L.geoJSON(s.outline, { style:() => ({ color:css('--site'), weight:2, fillOpacity:.12 }) }).addTo(map);
  const b = g.getBounds();
  L.circleMarker([s.lat, s.lon], { radius:7, weight:2, color:'#fff', fillColor:css('--site'), fillOpacity:1 })
    .bindTooltip(s.name, { permanent:true, direction:'right', offset:[8,0] }).addTo(map);
  for (const r of D.routes.filter(r => r.project_id === s.id)) {
    const colour = css('--point');
    const line = r.route.map(([x, y]) => [y, x]);
    L.polyline(line, { color:colour, weight:3, dashArray:'2 6', lineCap:'round' })
      .bindTooltip(`${s.name}, from ${r.start.replace('_', ' ')}: ${r.walk_minutes} min, ${r.walk_metres} m to ${r.station_name} ${r.exit_code}`).addTo(map);
    L.circleMarker(line[0], { radius:4, weight:2, color:colour, fillColor:'#fff', fillOpacity:1 }).addTo(map);
    L.circleMarker(line[line.length - 1], { radius:5, weight:3, color:colour, fillColor:'#fff', fillOpacity:1 }).addTo(map);
    b.extend(line);
    // the mapped road crossings the walk relies on; unmarked ones stand out for review
    for (const c of r.road_crossings) {
      const unmarked = c.crossing === 'unmarked';
      L.circleMarker([c.lat, c.lon], { radius:unmarked ? 8 : 5, weight:2, color:unmarked ? css('--fail') : css('--road'), fillColor:'#fff', fillOpacity:1 })
        .bindTooltip(`${s.name}: crossing ${c.crossing || '(no type)'} on ${c.highway} ${c.way}`, { permanent:unmarked, direction:'top' }).addTo(map);
    }
    for (const c of r.barrier_crossings)
      L.circleMarker([c.lat, c.lon], { radius:9, weight:3, color:css('--fail'), fillOpacity:0 })
        .bindTooltip(`${s.name}: crosses ${c.barrier} without a mapped bridge`, { permanent:true }).addTo(map);
  }
  bounds[s.id] = b;
  const el = document.createElement('div');
  el.className = 'site';
  const walks = D.routes.filter(r => r.project_id === s.id).map(r =>
    `<div class="walk">From ${r.start.replace('_', ' ')}: <b>${r.walk_minutes} min</b>, ${r.walk_metres} m to ${r.station_name.replace(' MRT STATION', '')} ${r.exit_code} (start gap ${r.start_gap_m} m, ${r.exits_considered} exits considered)` +
    (r.flag ? `<div class="bad">REVIEW: start gap ${r.start_gap_m} m is over ${D.flag_m} m (figure not changed)</div>` : '') +
    (r.start_note ? `<div class="exc">Start leg: ${r.start_note}</div>` : '') +
    (r.road_crossings || []).filter(c => c.crossing === 'unmarked').map(c =>
      `<div class="bad">REVIEW: relies on an unmarked crossing (${c.highway} ${c.way}, crossing=unmarked) at ${c.lat},${c.lon}</div>`).join('') +
    (r.road_crossings && r.road_crossings.length ? `<div class="m">Road crossings used: ${r.road_crossings.map(c => c.crossing || '(no type)').join(', ')}</div>` : '') +
    (r.barrier_crossings || []).map(c => `<div class="bad">FAIL: crosses ${c.barrier} (${c.barrier_id}) on ${c.on} without a mapped bridge or underpass</div>`).join('') +
    `</div>`).join('');
  el.innerHTML = `<h2>${s.name}</h2><div class="m">${s.osm_id} · ${s.area_ha} ha · ${s.case}</div>` +
    `<ul>${s.checks.map(c => `<li class="${c.ok === 'pass' ? 'ok' : c.ok === 'exception' ? 'exc' : 'bad'}">${c.ok}: ${c.check}: ${c.detail}</li>`).join('')}</ul>` + walks;
  el.addEventListener('click', () => map.flyToBounds(bounds[s.id], { paddingTopLeft:[380, 40], paddingBottomRight:[40, 40], maxZoom:18, duration:.5 }));
  document.getElementById('list').appendChild(el);
}
</script></body></html>
"""
