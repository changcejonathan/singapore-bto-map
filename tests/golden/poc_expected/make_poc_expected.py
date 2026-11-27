"""Write tests/golden/poc_expected/ from the archived proof of concept (poc_pipeline/).

The PoC stays in the private archive; the public repository has only these expected values,
which the golden parity tests and `python -m pipeline compare-poc` read. Only the columns those
read are kept, and nothing the PoC got from OneMap: its site points (lat, lon,
location_method), walks, and the B_500m / B_1000m resale variants (resale blocks placed with
OneMap) are dropped, as is the site outlines' `onemap_points_outside` property.

Run from the repo root where poc_pipeline/ exists:

    python tests/golden/poc_expected/make_poc_expected.py

tests/golden/test_poc_expected.py checks the committed files equal this output whenever
poc_pipeline/ is present.
"""
import csv
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
POC = ROOT / "poc_pipeline"
OUT = Path(__file__).resolve().parent
R = "2026-06"


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def csv_text(columns, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n")
    w.writeheader()
    w.writerows({c: r[c] for c in columns} for r in rows)
    return buf.getvalue()


def expected():
    """{file name: text} for every file in poc_expected/."""
    files = {}
    files["projects.csv"] = csv_text(
        ["project_id", "town", "project_name", "classification", "subsidy_recovery_pct", "mop_years"],
        read(POC / "manual" / "projects.csv"))
    files["flat_types.csv"] = csv_text(
        ["project_id", "flat_type", "flat_variant", "units", "floor_area_sqm",
         "internal_floor_area_sqm", "price_min", "price_max", "est_wait_months"],
        read(POC / "manual" / "flat_types.csv"))
    pj = json.loads((POC / "web" / "data" / "projects.json").read_text(encoding="utf-8"))
    files["projects_json_flats.csv"] = csv_text(
        ["project_id", "town", "project_name", "classification", "flat_type", "units",
         "floor_area_sqm", "price_min", "price_max"],
        [{**{k: p[k] for k in ("project_id", "town", "project_name", "classification")},
          **{k: str(f[k]) for k in ("flat_type", "units", "floor_area_sqm", "price_min", "price_max")}}
         for p in pj["exercises"][R] for f in p["flat_types"]])
    # HDB's printed comparables repeat on each variant row; A_town alone carries them once.
    files["hdb_comparables.csv"] = csv_text(
        ["project_name", "flat_type", "has_hdb_row", "hdb_min", "hdb_max", "hdb_area"],
        [r for r in read(POC / "resale_vs_hdb.csv") if r["variant"] == "A_town"])
    files["resale_tiered.csv"] = csv_text(
        ["project_id", "flat_type", "tier", "n", "median", "q1", "q3", "min", "max",
         "median_lease_ceil", "comparable_n", "comparable_min", "comparable_max"],
        read(POC / "resale_tiered.csv"))
    poly = json.loads((POC / "site_polygons.geojson").read_text(encoding="utf-8"))
    features = [{"type": "Feature",
                 "properties": {k: f["properties"][k] for k in ("project_id", "project_name", "osm_way_id")},
                 "geometry": f["geometry"]} for f in poly["features"]]
    files["site_outlines.geojson"] = json.dumps(
        {"type": "FeatureCollection", "features": features}, ensure_ascii=False) + "\n"
    return files


if __name__ == "__main__":
    for name, text in expected().items():
        (OUT / name).write_text(text, encoding="utf-8", newline="")
        print("wrote", (OUT / name).relative_to(ROOT).as_posix())
