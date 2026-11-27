"""2026-06 against the PoC (block 5): `python -m pipeline compare-poc`.

Compares the derived outlines and resale tiers with the PoC's site outlines and resale tiers,
and each resale median with HDB's printed comparable range. Nothing here writes a processed
table. The PoC's figures are read from tests/golden/poc_expected/ (written from the PoC by
make_poc_expected.py; the PoC itself is in a private archive, not in this repository).

The PoC's site points and walks came from OneMap. Since the OSM pivot (user, 2026-11-09;
every release on rule v3 points and OSM walks from osm-walks step 6) they differ on purpose,
and their comparison was removed with the OneMap client (osm-walks step 5); LEARNINGS records
the change.
"""
import csv
import json

from pipeline.sources import read_csv, write_csv

POC_EXPECTED = "tests/golden/poc_expected"


def poc_rows(root, name):
    path = root / POC_EXPECTED / name
    if not path.exists():
        return None
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


REPORT_COLUMNS = ["item", "project_id", "flat_type", "field", "poc", "now", "result", "note"]
# Deliberate differences from the PoC (schema, block 5): tier `none` leaves n blank (the PoC
# wrote 0); tier `reference` keeps only ref_n, ref_median, ref_median_lease_years.
RESALE_FIELDS = {"85+": [("tier", "tier"), ("n", "n"), ("median", "median"), ("q1", "q1"),
                         ("q3", "q3"), ("min", "min"), ("max", "max")],
                 "reference": [("tier", "tier"), ("ref_n", "n"), ("ref_median", "median"),
                               ("ref_median_lease_years", "median_lease_ceil"),
                               ("comparable_k", "comparable_n"),
                               ("comparable_min", "comparable_min"),
                               ("comparable_max", "comparable_max")],
                 "none": [("tier", "tier"), ("comparable_k", "comparable_n"),
                          ("comparable_min", "comparable_min"),
                          ("comparable_max", "comparable_max")]}
RESALE_FIELDS["75+"] = RESALE_FIELDS["85+"]


def poc_report(root, release="2026-06", say=print, write=True):
    """data/interim/<release>/poc_comparison.csv: the derived tables against the PoC's
    site_outlines.geojson and resale_tiered.csv (poc_expected/), plus each resale median against HDB's printed
    comparable range (the plan's validation: gaps explained in writing). Returns the number of
    PoC mismatches."""
    derived = root / "data" / "processed" / "derived" / release
    rd = lambda p: read_csv(p)[1]
    out = []

    outlines = {r["project_id"]: r for r in rd(derived / "site_outlines.csv")}
    for f in json.loads((root / POC_EXPECTED / "site_outlines.geojson").read_text(encoding="utf-8"))["features"]:
        pid, o = f["properties"]["project_id"], outlines.get(f["properties"]["project_id"])
        same_id = o and o["osm_id"] == f"way/{f['properties']['osm_way_id']}"
        same_geo = o and json.loads(o["outline"]) == f["geometry"]
        out.append({"item": "outline", "project_id": pid, "field": "osm_id + geometry",
                    "poc": f"way/{f['properties']['osm_way_id']}", "now": o["osm_id"] if o else "",
                    "result": "same" if same_id and same_geo else "DIFFERENT"})
    levels = {(r["project_id"], r["flat_type"]): r for r in rd(derived / "resale_levels.csv")}
    for p in poc_rows(root, "resale_tiered.csv") or []:
        r = levels.get((p["project_id"], p["flat_type"]), {})
        for a, b in RESALE_FIELDS[p["tier"]]:
            out.append({"item": "resale", "project_id": p["project_id"], "flat_type": p["flat_type"],
                        "field": a, "poc": p[b], "now": r.get(a, ""),
                        "result": "same" if str(r.get(a, "")) == str(p[b]) else "DIFFERENT"})
        if p["tier"] == "none":
            out.append({"item": "resale", "project_id": p["project_id"], "flat_type": p["flat_type"],
                        "field": "n", "poc": p["n"], "now": r.get("n", ""),
                        "result": "deliberate" if r.get("n", "") == "" else "DIFFERENT",
                        "note": "tier none: n blank by schema (PoC wrote 0)"})

    comps = {(r["project_id"], r["flat_type"]): r
             for r in rd(root / "data/processed" / release / "hdb_resale_comparables.csv")}
    for key, r in levels.items():
        c = comps.get(key)
        med = r["median"] or r["ref_median"]
        if not c or c["no_comparables"] == "true" or not med:
            res = ("HDB prints no comparables" if c and c["no_comparables"] == "true"
                   else "no HDB row" if not c else f"no median (tier {r['tier'] or 'blank'})")
            out.append({"item": "vs HDB comparables", "project_id": key[0], "flat_type": key[1],
                        "field": "median", "now": med, "result": res})
            continue
        lo, hi, m = int(c["resale_price_min"]), int(c["resale_price_max"]), int(med)
        res = "inside" if lo <= m <= hi else "below" if m < lo else "above"
        out.append({"item": "vs HDB comparables", "project_id": key[0], "flat_type": key[1],
                    "field": "median" if r["median"] else "ref_median",
                    "poc": f"HDB {lo}-{hi} ({c['resale_floor_area_sqm']})", "now": m,
                    "result": res, "note": f"tier {r['tier']}"})
    out = [{k: "" for k in REPORT_COLUMNS} | r for r in out]
    if write:
        write_csv(root / "data" / "interim" / release / "poc_comparison.csv", REPORT_COLUMNS, out)
    bad = [r for r in out if r["result"] == "DIFFERENT"]
    for item in dict.fromkeys(r["item"] for r in out):
        rows = [r for r in out if r["item"] == item]
        tally = {}
        for r in rows:
            tally[r["result"]] = tally.get(r["result"], 0) + 1
        say(f"  {item}: " + ", ".join(f"{k} {v}" for k, v in tally.items()))
    for r in bad:
        say(f"  DIFFERENT {r['item']} {r['project_id']} {r['flat_type']} {r['field']}: "
            f"PoC {r['poc']}, now {r['now']}")
    return len(bad)
