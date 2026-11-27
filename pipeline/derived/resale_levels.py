"""Resale price level per project x flat type (ported from poc_pipeline/resale_levels.py,
tiered(); rule: settings.yaml resale_tier_rule, poc_pipeline/LEARNINGS_APPLIED.md Step 3).

- Window: the 12 full months before the launch month, by the resale `month` field. The launch
  month is the `launched` row's effective_date in status.csv. Same rule for every release.
- Completeness: the dataset must contain the window's last month, with at least
  last_month_min_share of the median monthly count of the 11 months before it. Otherwise
  ResaleError: stop and report.
- Matching: resale town equals the project's town, upper-cased; resale flat_type from
  resale_flat_type_map (variants and White options take their base flat type).
- Tiers, in order: the first of lease_tiers (remaining lease at sale >= value) with at least
  min_n sales -> n, median, q1, q3, min, max of those sales. Else `reference` when all sales
  number at least min_n -> ref_n, ref_median and ref_median_lease_years (the median remaining
  lease rounded up). Else `none`. For reference and none, comparable_k / comparable_min /
  comparable_max are the count and range of sales with remaining lease >= the widest tier,
  never a median of them.
- Statistics: pandas quantiles with linear interpolation, rounded to whole SGD with Python's
  round() (ties to even), exactly as the PoC.
- Blank level with blank_reason: flat types mapped to no resale type (CCA), and towns in
  towns_without_resale_data (Tengah: tier none). A town that's in neither the dataset nor that
  list fails as a possible name mismatch.
"""
import math
import re
from fractions import Fraction

import pandas as pd

from pipeline.derived import inputs

LEASE_RE = re.compile(r"(\d+) years?(?: (\d+) months?)?")
COLUMNS = ["project_id", "flat_type", "resale_town", "resale_flat_type", "tier", "window_start",
           "window_end", "n", "median", "q1", "q3", "min", "max", "comparable_k",
           "comparable_min", "comparable_max", "ref_n", "ref_median", "ref_median_lease_years",
           "blank_reason", "note", "source_ref"]


class ResaleError(Exception):
    pass


def parse_lease(s):
    """'61 years 04 months' / '61 years 01 month' / '61 years' -> decimal years."""
    m = LEASE_RE.fullmatch(str(s).strip())
    if not m:
        raise ResaleError(f"unparseable remaining_lease {s!r}")
    return int(m.group(1)) + int(m.group(2) or 0) / 12


def window(launch_date, months):
    """('YYYY-MM', 'YYYY-MM'): the `months` full months ending the month before launch."""
    y, m = int(launch_date[:4]), int(launch_date[5:7])
    end = y * 12 + (m - 1) - 1          # month index of the month before launch
    start = end - (months - 1)
    fmt = lambda i: f"{i // 12:04d}-{i % 12 + 1:02d}"
    return fmt(start), fmt(end)


def prev_months(month, n):
    y, m = int(month[:4]), int(month[5:7])
    i = y * 12 + m - 1
    return [f"{(i - k) // 12:04d}-{(i - k) % 12 + 1:02d}" for k in range(n, 0, -1)]


def completeness(data, end, share):
    """(ok, detail) for the window's last month against the 11 months before it."""
    counts = data.month.value_counts()
    last = int(counts.get(end, 0))
    before = [int(counts.get(m, 0)) for m in prev_months(end, 11)]
    med = float(pd.Series(before).median())
    ok = last > 0 and last >= share * med
    return ok, (f"{end}: {last} sales; median of the 11 months before {med:g}; "
                f"{last / med:.0%} (minimum {share:.0%})" if med else f"{end}: no prior months")


def stats(prices):
    return {"n": len(prices), "median": round(prices.median()), "q1": round(prices.quantile(0.25)),
            "q3": round(prices.quantile(0.75)), "min": round(prices.min()), "max": round(prices.max())}


def tiered(sales, rule):
    """The record for one project x flat type's same-town sales (with `lease_yrs`)."""
    blank = {k: "" for k in COLUMNS}
    for years in rule["lease_tiers"]:
        s = sales[sales.lease_yrs >= years]
        if len(s) >= rule["min_n"]:
            return {**blank, "tier": f"{years}+", **stats(s.resale_price)}
    comp = sales[sales.lease_yrs >= rule["lease_tiers"][-1]].resale_price
    out = {**blank, "comparable_k": len(comp),
           "comparable_min": round(comp.min()) if len(comp) else "",
           "comparable_max": round(comp.max()) if len(comp) else ""}
    if len(sales) >= rule["min_n"]:
        return {**out, "tier": "reference", "ref_n": len(sales),
                "ref_median": round(sales.resale_price.median()),
                "ref_median_lease_years": math.ceil(sales.lease_yrs.median())}
    return {**out, "tier": "none"}


def load(root, release):
    """(dataframe of every sale, the snapshot path)."""
    path, _ = inputs.resolve(root, release, "resale_prices")
    data = pd.read_csv(root / path, dtype={"month": str, "town": str, "flat_type": str})
    return data, path


def compute(root, release, launch_date, projects, flat_types, settings, data=None, path=None):
    """(rows, notes). projects: processed projects rows; flat_types: processed flat_types rows."""
    rule, type_map = settings["resale_tier_rule"], settings["resale_flat_type_map"]
    if data is None:
        data, path = load(root, release)
    start, end = window(launch_date, rule["window_months"])
    share = float(Fraction(str(rule["last_month_min_share"])))
    ok, detail = completeness(data, end, share)
    if not ok:
        raise ResaleError(f"resale dataset {path} incomplete for the {release} window "
                          f"{start} to {end}: {detail}. Stopped; refetch resale_prices or report.")
    towns = set(data.town.unique())
    no_data = set(rule.get("towns_without_resale_data") or [])
    win = data[data.month.between(start, end)].copy()
    win["lease_yrs"] = win.remaining_lease.map(parse_lease)
    by_type = {e["flat_type"]: e for e in type_map}

    rows, notes = [], [f"resale window {start} to {end} from {path}; completeness {detail}"]
    for p in projects:
        town = p["town"].upper()
        if town not in towns and town not in no_data:
            raise ResaleError(f"{p['project_id']}: town {town!r} is not in the resale dataset "
                              f"and not in towns_without_resale_data: a name mismatch?")
        for ft in dict.fromkeys(f["flat_type"] for f in flat_types
                                if f["project_id"] == p["project_id"]):
            m = by_type[ft]
            base = {k: "" for k in COLUMNS} | {
                "project_id": p["project_id"], "flat_type": ft, "resale_town": town,
                "resale_flat_type": m["resale_flat_type"] or "", "window_start": start,
                "window_end": end, "note": m.get("note", ""), "source_ref": path}
            if m["resale_flat_type"] is None:
                rows.append({**base, "resale_town": "", "blank_reason": m["blank_reason"]})
                continue
            sales = win[(win.town == town) & (win.flat_type == m["resale_flat_type"])]
            rec = {**base, **{k: v for k, v in tiered(sales, rule).items() if v != ""}}
            if town in no_data:
                if len(data[data.town == town]):
                    raise ResaleError(f"{town} is listed in towns_without_resale_data but the "
                                      f"dataset has sales there now: review the list")
                rec["blank_reason"] = (f"No resale flats in {p['town']} in the resale dataset: "
                                       f"no flats there have been resold yet")
            rows.append(rec)
    counts = {t: sum(r["tier"] == t for r in rows) for t in ("85+", "75+", "reference", "none", "")}
    weak = counts["reference"] + counts["none"]
    mapped = len(rows) - counts[""]
    notes.append("resale tiers: " + ", ".join(f"{t or 'blank'} {n}" for t, n in counts.items()))
    if mapped and weak > Fraction(rule["warn_share"]) * mapped:
        notes.append(f"WARNING: {weak} of {mapped} mapped pairs are reference or none "
                     f"(more than {rule['warn_share']})")
    return rows, notes
