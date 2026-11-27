"""Recompute the figures behind the five resale-gap explanations in docs/LEARNINGS.md
("Resale medians against HDB's printed comparables, 2026-02 and 2026-11").

Read-only: writes nothing. Run from the repo root, inside the activated env:

    python dev/resale_gaps.py

Each pair reads only the snapshots its frozen release pins (data/processed/frozen/<id>/
inputs.csv): the resale prices, and the OSM walking network, barriers and bounding roads for
street positions. Those are local raw files; the script checks each one's sha256 against the
pin and stops if one is missing or differs.

"Where in the town" is coarse. A resale row gives only a block and a street name, so each
street name is expanded (NTH -> North, AVE -> Avenue, ...) and matched to the named OSM ways in
those snapshots, and the distance is from the site point (data/curated/site_locations.csv) to
the street's nearest mapped point. A long street can pass near the site while its blocks are
far away. A street outside the 2.5 km walk box, or mapped under another name, shows as not in
the snapshots. Nothing here shows which flats HDB used.
"""
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.derived.resale_levels import parse_lease  # noqa: E402

PAIRS = [("2026-02", "Tampines Bliss", "3-room"), ("2026-02", "Tampines Bliss", "4-room"),
         ("2026-02", "Kim Keat Crest", "3-room"), ("2026-11", "Sembawang Anchor", "4-room"),
         ("2026-11", "Bayshore Sails", "3-room")]
OSM_INPUTS = ["osm_walk_network", "osm_walk_barriers", "osm_bounding_roads"]
ABBR = {"NTH": "North", "STH": "South", "ST": "Street", "AVE": "Avenue", "CTRL": "Central",
        "DR": "Drive", "RD": "Road", "CRES": "Crescent", "PK": "Park", "LOR": "Lorong",
        "UPP": "Upper", "CL": "Close", "HTS": "Heights", "TER": "Terrace", "BT": "Bukit"}
LEASE_BAND = 2      # HDB's printed remaining lease, plus or minus this many years
NEAR_M = 1500       # "near the site" for the 85+ tier
pd.set_option("display.width", 200)


def csv(p):
    return pd.read_csv(ROOT / p, dtype=str, keep_default_na=False)


def pinned(inputs, name):
    row = inputs[inputs.input == name].iloc[0]
    path = ROOT / row.path
    if not path.exists():
        sys.exit(f"{row.path} is not present (local raw file); can't recompute")
    if hashlib.sha256(path.read_bytes()).hexdigest() != row.sha256:
        sys.exit(f"{row.path} differs from its pin in inputs.csv")
    return path


def osm_name(street):
    return " ".join(ABBR.get(w, w.capitalize()) for w in street.split())


def metres(lat1, lon1, lat2, lon2):
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    return 6371000 * math.hypot(x, math.radians(lat2 - lat1))


def street_points(inputs):
    out = {}
    for name in OSM_INPUTS:
        for e in json.loads(pinned(inputs, name).read_text(encoding="utf-8"))["elements"]:
            n = e.get("tags", {}).get("name")
            if e["type"] == "way" and n and "geometry" in e:
                out.setdefault(n, []).extend((g["lat"], g["lon"]) for g in e["geometry"])
    return out


def line(label, s, lo, hi):
    if s.empty:
        return f"  {label}: 0 sales"
    p = s.resale_price
    return (f"  {label}: n {len(p)}, median {round(p.median()):,}, "
            f"{int(p.between(lo, hi).sum())} inside HDB's range")


def show(df, cols):
    return df.to_string(index=False, columns=cols) if len(df) else "  (none)"


for rel, name, ft in PAIRS:
    fz = f"data/processed/frozen/{rel}"
    inputs = csv(f"{fz}/inputs.csv")
    pid = csv(f"{fz}/tables/projects.csv").query("project_name == @name").project_id.iloc[0]
    lvl = csv(f"{fz}/derived/resale_levels.csv").query("project_id == @pid and flat_type == @ft").iloc[0]
    hc = csv(f"{fz}/tables/hdb_resale_comparables.csv").query(
        "project_id == @pid and flat_type == @ft").iloc[0]
    lo, hi = int(hc.resale_price_min), int(hc.resale_price_max)
    areas = [int(x) for x in re.findall(r"\d+", hc.resale_floor_area_sqm)]
    a_lo, a_hi = min(areas), max(areas)
    h_lease = int(hc.comparable_remaining_lease_years)
    site = csv("data/curated/site_locations.csv").query(
        "release == @rel and project_name == @name").iloc[0]
    slat, slon = float(site.lat), float(site.lon)

    d = pd.read_csv(pinned(inputs, "resale_prices"), dtype={"month": str, "block": str})
    s = d[(d.town == lvl.resale_town) & (d.flat_type == lvl.resale_flat_type)
          & d.month.between(lvl.window_start, lvl.window_end)].copy()
    s["lease"] = s.remaining_lease.map(parse_lease).round(1)
    geo = street_points(inputs)
    dist = {st: (min(metres(slat, slon, a, b) for a, b in geo[osm_name(st)])
                 if osm_name(st) in geo else None) for st in s.street_name.unique()}
    s["street_m"] = s.street_name.map(dist)
    tier = s[s.lease >= 85]
    at_area = s.floor_area_sqm.between(a_lo, a_hi)
    at_lease = s.lease.between(h_lease - LEASE_BAND, h_lease + LEASE_BAND)
    cols = ["month", "block", "street_name", "floor_area_sqm", "lease", "street_m", "resale_price"]

    print("=" * 96)
    print(f"{rel} {name} {ft} ({lvl.resale_town}, window {lvl.window_start} to {lvl.window_end})")
    print(f"  ours: tier {lvl.tier}, n {lvl.n}, median {int(lvl['median']):,}")
    print(f"  HDB:  {lo:,} to {hi:,}, {hc.resale_floor_area_sqm}, about {h_lease} years left")
    print(f"  recomputed 85+: n {len(tier)}, median {round(tier.resale_price.median()):,}, "
          f"equal to frozen: {str(len(tier)) == lvl.n and str(round(tier.resale_price.median())) == lvl['median']}")
    print(f"  85+ median lease {tier.lease.median():.1f}; by floor area (count, median):")
    print(tier.groupby("floor_area_sqm").resale_price.agg(["count", "median"]).to_string())

    print("Lease and floor area")
    print(line(f"85+ at HDB's floor area ({a_lo}-{a_hi} sqm)", tier[tier.floor_area_sqm.between(a_lo, a_hi)], lo, hi))
    print(line("any lease at HDB's floor area", s[at_area], lo, hi))
    print(line(f"lease {h_lease}+/-{LEASE_BAND}", s[at_lease], lo, hi))
    both = s[at_area & at_lease]
    print(line(f"lease {h_lease}+/-{LEASE_BAND} and HDB's floor area", both, lo, hi))
    print(show(both.sort_values("resale_price"), cols))

    print("Location (85+ tier, nearest mapped point of each street)")
    print(line(f"85+ on streets within {NEAR_M:,} m", tier[tier.street_m <= NEAR_M], lo, hi))
    g = tier.groupby("street_name").agg(n=("resale_price", "size"), median=("resale_price", "median"),
                                        lease=("lease", "median"), m=("street_m", "first"))
    print(g.sort_values("m", na_position="last").to_string(formatters={
        "median": "{:,.0f}".format, "lease": "{:.1f}".format,
        "m": lambda v: "not in snapshots" if pd.isna(v) else f"{v:,.0f} m"}))

    print("Window sales priced exactly at HDB's min or max (any lease)")
    print(show(s[s.resale_price.isin([lo, hi])].sort_values("resale_price"), cols))
