"""Recompute the figures in docs/writeup.md (its appendix cites each section by A-number).

Read-only: reads tracked files and git history, writes nothing. Run from the repo root,
inside the activated env:

    python dev/writeup_numbers.py

A15 also reads two local raw resale snapshots and is skipped when they're absent. A7, A8,
A9 and A10 come from commands (compare-poc, run, pytest, smoke), not from this script;
A13 comes from docs/LEARNINGS.md (OneMap figures stay out of git). A17 and A18 read the
private development history and are skipped where it is absent (the public repository).
"""
import json
import subprocess
from collections import Counter
from io import StringIO
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
R = ["2026-02", "2026-06", "2026-11"]
FIRST_FREEZE = "fe85a46^"     # the commit before 2026-02 and 2026-06 were unfrozen
BEFORE_PIVOT = "8efd897^"     # site_locations.csv before 2026-11 moved to rule v3


def csv(p):
    return pd.read_csv(ROOT / p, dtype=str, keep_default_na=False)


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout


def has_commit(rev):
    """A17 and A18 read the private development history; the public repository, one commit
    exported from it, doesn't have those commits, so they are skipped there."""
    return subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"], cwd=ROOT,
                          capture_output=True).returncode == 0


def frozen(r, part):
    return csv(f"data/processed/frozen/{r}/{part}.csv")


print("== A1 releases")
for r in R:
    rel = frozen(r, "tables/releases").iloc[0]
    ft = frozen(r, "tables/flat_types")
    units = ft["units"].astype(int).sum()
    print(r, "projects", len(frozen(r, "tables/projects")), "| flat_type rows", len(ft),
          "| annex units", units, "| press-release total", rel["release_total_units"],
          "| equal", str(units) == rel["release_total_units"])

print("== A2 manifest")
mf = csv("data/manifest.csv")
print("rows", len(mf), "MB", round(mf.bytes.astype(int).sum() / 1e6, 1),
      "by publisher", dict(Counter(mf.publisher)))

print("== A3 outline winding (exterior ring shoelace in lon/lat; > 0 = anticlockwise)")
anti = total = 0
for r in R:
    for g in frozen(r, "derived/site_outlines").outline:
        g = json.loads(g)
        ring = (g["coordinates"] if g["type"] == "Polygon" else g["coordinates"][0])[0]
        total += 1
        anti += sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:])) > 0
print("anticlockwise", anti, "of", total)

print("== A4 catalogue")
slots = yaml.safe_load((ROOT / "config/slots.yaml").read_text(encoding="utf-8"))
print("slots", len(slots["slots"]), "tables", len(slots["tables"]))

print("== A5 policy")
reg = csv("data/processed/policy/policy_registry.csv")
print("versions", len(reg), dict(Counter(reg.domain)))
for f in ["classification_rules", "financing_rules", "grant_tiers", "allocation_quotas"]:
    print(" keyed", f, len(csv(f"data/curated/{f}_entries.csv")))
pm = csv("data/curated/policy_mapping.csv")
print("mapping rows", len(pm), "confirmed", (pm.checked_on != "").sum(),
      "with exception", (pm.exception_note != "").sum())

print("== A6 site plans")
sp = csv("data/curated/site_plan_units.csv")
for r in R:
    s = sp[sp.release == r]
    print(r, "rows", len(s), "projects", s.project_name.nunique(), "home-ownership units",
          s[s.tenure == "home_ownership"]["units"].astype(int).sum(),
          "rental rows", (s.tenure == "rental").sum())
print("total rows", len(sp))

print("== A8 checks")
for r in R:
    c = csv(f"data/interim/{r}/checks.csv")
    print(r, "checks", len(c), dict(Counter(c.ok)))

print("== A11 resale levels")
rl = pd.concat([frozen(r, "derived/resale_levels").assign(rel=r) for r in R])
tier = rl.tier.replace("", "(blank)")
print("rows", len(rl), dict(Counter(tier)))
blank = rl.tier.isin(["none", ""])
print("rows with no figure (tier none or blank)", blank.sum(),
      "| all with blank_reason", bool((rl[blank].blank_reason != "").all()),
      "| none or blank with a median", int((rl[blank]["median"] != "").sum()),
      "| reference rows with ref_median", int((rl[rl.tier == "reference"].ref_median != "").sum()))
for r in R:
    x = rl[(rl.rel == r) & rl.tier.isin(["85+", "75+"])]
    j = x.merge(frozen(r, "tables/hdb_resale_comparables"), on=["project_id", "flat_type"])
    j = j[(j.resale_price_min != "") & (j["median"] != "")]
    j = j.merge(frozen(r, "tables/projects")[["project_id", "project_name"]], on="project_id")
    med, lo, hi = (j[c].astype(float) for c in ("median", "resale_price_min", "resale_price_max"))
    print(r, "pairs", len(j), "inside", ((med >= lo) & (med <= hi)).sum(),
          "below", (med < lo).sum(), "above", (med > hi).sum())
    for _, y in j[(med < lo) | (med > hi)].iterrows():
        side = "below" if float(y["median"]) < float(y.resale_price_min) else "above"
        print("   ", side, y.project_name, y.flat_type)

print("== A12 sign-offs")
sl = csv("data/curated/site_locations.csv")
pf = csv("config/panel_facts.csv")
print("locations", len(sl), "confirmed", (sl.confirmed_by != "").sum(),
      "| road exceptions", (sl.road_check_exceptions != "").sum(),
      "| roads keyed", sum(len([x for x in b.split("|") if x]) for b in sl.bounding_roads),
      "| wording rows", len(pf), "approved", pf.approval.str.startswith("approved").sum())

print("== A14 walks")
w = pd.concat([frozen(r, "derived/walk_to_mrt") for r in R])
m, mt = w.walk_minutes.astype(float), w.walk_metres.astype(float)
print("walks", len(w), "| minutes median", m.median(), "range", m.min(), m.max(),
      "| metres median", mt.median(), "range", mt.min(), mt.max(),
      "| stations", w.station_name.nunique(),
      "| start gap > 100 m", (w.start_gap_m.astype(float) > 100).sum())

print("== A15 resale revision (local raw files)")
raw = ROOT / "data/raw/datagovsg"
for f in ["resale_prices_2017_onwards.csv", "resale_prices_2026-11-07T0307.csv"]:
    if not (raw / f).exists():
        print(f, "not present; skipped")
        continue
    c = pd.read_csv(raw / f, usecols=["month"], dtype=str).month.value_counts()
    print(f, "2026-09", c.get("2026-09"), "2026-10", c.get("2026-10"))

print("== A16 June launch-table parity with the PoC (what tests/golden/test_poc_parity.py compares)")
j_ft = csv("data/processed/2026-06/flat_types.csv")
j_pr = csv("data/processed/2026-06/projects.csv")
j_hc = csv("data/processed/2026-06/hdb_resale_comparables.csv")
print("projects", len(j_pr), "| flat_type rows", len(j_ft),
      "x units, floor area, price min/max, waiting time",
      "| comparables rows", len(j_hc), "with a printed range", (j_hc.no_comparables == "false").sum())

print("== A17 site points before the pivot")
if not has_commit(BEFORE_PIVOT):
    print("private development history not present; skipped")
else:
    old = pd.read_csv(StringIO(git("show", f"{BEFORE_PIVOT}:data/curated/site_locations.csv")),
                      dtype=str, keep_default_na=False)
    print("rows", len(old), dict(Counter(old.location_method)),
          [n for n, x in zip(old.project_name, old.location_method) if x != "onemap_search"])

print("== A18 re-freeze against the first freezes")
if not has_commit(FIRST_FREEZE):
    print("private development history not present; skipped")
else:
    for r in ["2026-02", "2026-06"]:
        before = set(git("ls-tree", "-r", "--name-only", FIRST_FREEZE,
                         f"data/processed/frozen/{r}").split())
        now = set(git("ls-tree", "-r", "--name-only", "HEAD", f"data/processed/frozen/{r}").split())
        changed = [f for f in sorted(before & now)
                   if git("rev-parse", f"{FIRST_FREEZE}:{f}") != git("rev-parse", f"HEAD:{f}")]
        print(r, "files", len(now), "changed", [f.split(f"{r}/")[1] for f in changed],
              "added", sorted(now - before), "removed", sorted(before - now))
    print("2026-11 frozen before the re-freeze:",
          bool(git("ls-tree", "--name-only", FIRST_FREEZE, "data/processed/frozen/2026-11").strip()))
