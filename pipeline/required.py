"""The required-slot check: is a release ready for the site build in its current state?

settings.yaml `required_slots` lists, per state, the slots a release needs. Each slot is
judged filled, missing or logged missing:

- extracted launch slots (project_roster, supply_pricing, hdb_resale_comparables,
  subsidy_recovery): filled when run extracted them (an extraction error stops run first);
- policy slots (income_ceilings, financing_rules, classification_rules): filled when the
  release's policy_mapping row is confirmed and names a built version (pipeline/policy/
  lookup.py); income_ceilings must also have been extracted from the release's own annex;
- application_rates: filled when a final rate page was read;
- site_plan: every roster project has rows in data/curated/site_plan_units.csv, which run
  validates by the slot's rules (a failure there is exit 1, so filled means valid);
- site_location: every roster project has lat, lon, osm_id, outline_method and osm_snapshot in
  data/curated/site_locations.csv, and confirmed_by and confirmed_on are filled (block 5,
  user 2026-11-06: a proposed point isn't filled until it's confirmed). The point and outline
  checks themselves run in run's derived stage, where a failure is exit 1.

A missing slot may instead be listed in config/releases/<release>/missing_slots.csv (slot,
reason, learnings_ref, logged_on) when settings.yaml `may_be_logged_missing` allows it in
this state; the row must give a reason, a LEARNINGS.md entry it points to, and a date.

A slot that's still missing means "not ready for site build" (run exit 2, block 4 D1); a
broken missing_slots.csv is a real failure (exit 1).
"""
import re
from dataclasses import dataclass

from pipeline.config import releases_dir
from pipeline.policy import lookup
from pipeline.sources import read_csv
from pipeline.validate.rules import Check

EXTRACTED = {"project_roster", "supply_pricing", "hdb_resale_comparables", "subsidy_recovery"}
POLICY = {"income_ceilings", "financing_rules", "classification_rules"}
MISSING_COLUMNS = ["slot", "reason", "learnings_ref", "logged_on"]
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass
class SlotStatus:
    slot: str
    status: str         # filled | missing | logged_missing
    detail: str


def _curated(root, name):
    path = root / "data" / "curated" / f"{name}.csv"
    return read_csv(path)[1] if path.exists() else []


def _judge(root, release, slot, interim, roster_names):
    """(filled?, detail)."""
    if slot in EXTRACTED:
        rows = interim.get(slot)
        return (rows is not None, f"{len(rows)} rows extracted" if rows is not None
                else "not extracted")
    if slot in POLICY:
        if slot == "income_ceilings" and slot not in interim:
            return False, "not extracted from the release's administrative annex"
        try:
            pid = lookup.policy_id(root, release, slot)
            lookup.policy_rows(root, release, slot)
        except lookup.PolicyLookupError as e:
            return False, str(e)
        return True, f"{pid} (confirmed mapping)"
    if slot == "application_rates":
        rows = interim.get(slot)
        if not rows:
            return False, "no rate page captured"
        final = sorted({r["as_at"] for r in rows if r["final"] == "true"})
        if final:
            return True, f"final rates as at {final[-1]}"
        return False, f"only provisional rates (as at {max(r['as_at'] for r in rows)})"
    if slot == "site_plan":
        # run puts the release's site_plan_units rows here after validating them (keyed_checks)
        have = {r["project_name"] for r in interim.get("site_plan") or []}
        lacking = sorted(roster_names - have)
        return not lacking, (f"projects without site_plan_units rows: {lacking}" if lacking
                             else f"all {len(roster_names)} projects keyed")
    if slot == "site_location":
        rows = {r["project_name"]: r for r in _curated(root, "site_locations")
                if r["release"] == release}
        need = ["lat", "lon", "osm_id", "outline_method", "osm_snapshot"]
        unlocated = sorted(n for n in roster_names
                           if not all(rows.get(n, {}).get(f) for f in need))
        unconfirmed = sorted(n for n in roster_names - set(unlocated)
                             if not (rows[n]["confirmed_by"] and rows[n]["confirmed_on"]))
        problems = ([f"projects without a point and outline in site_locations: {unlocated}"]
                    if unlocated else []) + \
                   ([f"not confirmed (confirmed_by / confirmed_on blank): {unconfirmed}"]
                    if unconfirmed else [])
        return not problems, ("; ".join(problems) or
                              f"all {len(roster_names)} projects located and confirmed")
    return False, f"no rule for whether {slot} is filled"


def _missing_rows(root, release, state, settings, learnings_text):
    """({slot: row}, [problems]) from missing_slots.csv, if the release has one."""
    path = releases_dir(root) / release / "missing_slots.csv"
    if not path.exists():
        return {}, []
    columns, rows = read_csv(path)
    if columns != MISSING_COLUMNS:
        return {}, [f"missing_slots.csv columns {columns}, expected {MISSING_COLUMNS}"]
    allowed = settings.get("may_be_logged_missing") or {}
    out, problems = {}, []
    for r in rows:
        slot = r["slot"]
        if state not in (allowed.get(slot) or []):
            problems.append(f"{slot}: may not be logged missing in state {state} "
                            f"(settings.yaml may_be_logged_missing)")
        if not r["reason"] or not r["learnings_ref"]:
            problems.append(f"{slot}: reason and learnings_ref must be filled")
        elif r["learnings_ref"] not in learnings_text:
            problems.append(f"{slot}: learnings_ref {r['learnings_ref']!r} not found in docs/LEARNINGS.md")
        if not DATE.fullmatch(r["logged_on"]):
            problems.append(f"{slot}: logged_on {r['logged_on']!r} is not YYYY-MM-DD")
        if slot in out:
            problems.append(f"{slot}: listed twice")
        out[slot] = r
    return out, problems


def check(root, release, state, settings, interim):
    """([SlotStatus], [Check]) for the release in `state`."""
    required = (settings.get("required_slots") or {}).get(state) or []
    roster_names = {r["project_name"] for r in interim.get("project_roster") or []}
    learnings = root / "docs" / "LEARNINGS.md"
    text = learnings.read_text(encoding="utf-8") if learnings.exists() else ""
    logged, problems = _missing_rows(root, release, state, settings, text)

    statuses = []
    for slot in required:
        filled, detail = _judge(root, release, slot, interim, roster_names)
        if filled:
            if slot in logged:
                problems.append(f"{slot}: listed in missing_slots.csv but filled ({detail}); "
                                f"remove the row")
            statuses.append(SlotStatus(slot, "filled", detail))
        elif slot in logged:
            statuses.append(SlotStatus(slot, "logged_missing",
                                       f"{logged[slot]['reason']} (LEARNINGS: "
                                       f"{logged[slot]['learnings_ref']})"))
        else:
            statuses.append(SlotStatus(slot, "missing", detail))
    extra = sorted(set(logged) - set(required))
    problems += [f"{s}: listed in missing_slots.csv but not required in state {state}" for s in extra]
    checks = [Check("required_slots", "missing_slots.csv", not problems,
                    "; ".join(problems) or ("valid" if logged else "none listed"))]
    return statuses, checks
