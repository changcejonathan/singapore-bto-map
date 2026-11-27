"""python -m pipeline run <release>: the launch stages for one release.

1. Signature matching over the release's latest launch snapshots (catalogue.match_slot),
   and over every rate-page snapshot, each on its own (application_rates, block 4b).
2. One extractor per slot -> data/interim/<release>/<slot>.csv, plus extraction_log.csv.
   application_rates keeps one snapshot per 'as at' date by the D4 rule (extractor docs).
3. Validation: every slots.yaml rule for these slots, the cross-slot launch checks and the
   checks the extractors passed -> data/interim/<release>/checks.csv.
4. Release state (block 4c): the current state from status.csv (pipeline/state.py);
   releases.rates_status from the rate pages read; projects.subsidy_recovery_status from
   the release's mapped classification_rules version (pipeline/policy/lookup.py).
   The keyed release slots (site_plan, from data/curated/site_plan_units.csv) are validated
   by their slots.yaml rules, so a slot counts as filled only if its rows are valid.
5. Only if every check so far passes: the derived tables and their checks (block 5,
   pipeline/derived/stage.py): site_outlines, walk_to_mrt and resale_levels, from pinned
   inputs. A frozen release's rebuild must equal its frozen output (pipeline/freeze.py).
   Only if every check passes: the release tables -> data/processed/<release>/<table>.csv,
   the derived tables -> data/processed/derived/<release>/, and in data/interim/<release>/
   walk_to_mrt_detail.csv, derived_inputs.csv and (after `locate`) check_map.html.
6. The required-slot check for the current state (pipeline/required.py) ->
   data/interim/<release>/required_slots.csv.

Exit codes: 0 ready; 1 a check failed (data/processed/<release>/ not written); 2 every check
passed and the tables are written, but a required slot is still missing: not ready for
site build (block 4 D1). Any extraction error stops the run before anything is written.
"""
import importlib
from collections import Counter

from pipeline import catalogue, documents, freeze, required, state
from pipeline.derived import check_map, inputs, stage
from pipeline.extractors import application_rates
from pipeline.extractors.common import LOG_COLUMNS, PROVENANCE
from pipeline.policy import lookup
from pipeline.sources import read_csv, write_csv
from pipeline.tables import launch
from pipeline.validate import launch_checks, rates_checks
from pipeline.validate.rules import Check, run_slot_rules

LAUNCH_SLOTS = ["project_roster", "subsidy_recovery", "supply_pricing", "hdb_resale_comparables",
               "income_ceilings"]
# Parts read from the release's own documents; the rest are read by `python -m pipeline policy`.
RELEASE_PARTS = {"income_ceilings": {"ceiling_table", "extended_family_note"}}
LAUNCH_STATES = {"launched", "closed"}
# Read from every rate-page snapshot (data/raw/hdb/<release>/rates/), not the launch ones.
RATE_SLOTS = ["application_rates"]
# Keyed release slots: slot -> its file data/curated/<file>.csv. Validated by run.
KEYED_SLOTS = {"site_plan": "site_plan_units"}
LAUNCH_TABLES = ["releases", "projects", "flat_types", "hdb_resale_comparables"]


class RunError(Exception):
    pass


def interim_dir(root, release):
    return root / "data" / "interim" / release


def processed_dir(root, release):
    return root / "data" / "processed" / release


def _strings(rows):
    return [{k: "" if v is None else str(v) for k, v in r.items()} for r in rows]


def extract_all(root, release, cat):
    """({slot: Extract}, {slot: SlotMatch}, notes) for the launch slots."""
    docs = {name: documents.open_document(root, row)
            for name, row in documents.latest_snapshots(root, release).items()}
    try:
        matches, extracts, notes = {}, {}, []
        for slot in LAUNCH_SLOTS:
            matches[slot] = catalogue.match_slot(cat, slot, docs, RELEASE_PARTS.get(slot))
            notes += matches[slot].notes
            module = importlib.import_module(f"pipeline.extractors.{slot}")
            if slot == "income_ceilings":
                roster = _strings(extracts["project_roster"].rows)
                extracts[slot] = module.extract(release, cat.slots[slot], matches[slot], docs,
                                                roster)
            else:
                extracts[slot] = module.extract(release, cat.slots[slot], matches[slot], docs)
        return extracts, matches, notes
    finally:
        for d in docs.values():
            d.close()


def extract_rates(root, release, cat, roster):
    """(Extract, notes) for application_rates from every rate-page snapshot of the release,
    oldest first, after the D4 rule; (None, notes) when no rate page has been captured."""
    rows = documents.all_snapshots(root, release, "rates")
    if not rows:
        return None, [f"application_rates: no rate page captured for {release}"]
    snapshots, notes = [], []
    for row in rows:
        doc = documents.open_document(root, row)
        try:
            sm = catalogue.match_slot(cat, "application_rates", {row["source_name"]: doc})
            notes += [f"{doc.file}: {n}" for n in sm.notes]
            snapshots.append(application_rates.read_snapshot(
                release, cat.slots["application_rates"], sm, doc, roster, row["retrieved_at"]))
        finally:
            doc.close()
    return application_rates.select(release, snapshots), notes


def validate(cat, extracts, matches):
    interim = {slot: _strings(e.rows) for slot, e in extracts.items()}
    logs = [l for e in extracts.values() for l in _strings(e.log)]
    notes = []

    def matches_rule(slot, rule, rows, slots):
        allowed = cat.slots[slot]["schema"]["flat_type"]["allowed"]
        ok, detail, found = launch_checks.pr_table3_matches(matches[slot], interim, allowed)
        notes.extend(found)
        return ok, detail

    checks = []
    for slot in LAUNCH_SLOTS + [s for s in RATE_SLOTS if s in extracts]:
        checks += run_slot_rules(slot, cat.slots[slot], interim[slot], interim,
                                 {"matches": matches_rule,
                                  "units_match_supply": rates_checks.units_match_supply})
    checks += launch_checks.classification(interim, logs)
    checks += launch_checks.extractor_passes(logs)
    return interim, logs, checks, notes


def check_tables(cat, tables):
    out = []
    for name, rows in tables.items():
        key = cat.tables[name]["key"]
        counts = Counter(tuple(r[k] for k in key) for r in rows)
        dupes = [k for k, n in counts.items() if n > 1]
        out.append(Check(name, f"table key {key}", not dupes,
                         f"duplicate keys {dupes}" if dupes else f"{len(rows)} rows, keys unique"))
    return out


def keyed_checks(root, release, cat, interim):
    """The slots.yaml rules of the keyed release slots (site_plan, block 4c) on the release's
    rows of their curated file. The rows are added to `interim`, where the required-slot
    check finds them; a slot with no rows for the release is left to that check (missing)."""
    checks = []
    for slot, name in KEYED_SLOTS.items():
        path = root / "data" / "curated" / f"{name}.csv"
        rows = [r for r in read_csv(path)[1] if r["release"] == release] if path.exists() else []
        if rows:
            interim[slot] = rows
            checks += run_slot_rules(slot, cat.slots[slot], rows, interim, {})
    return checks


def release_state(root, release, current, status, interim):
    """(rates_status, {classification: subsidy_recovery} or None, [Check], [notes])."""
    checks, notes = [], []
    rates = interim.get("application_rates") or []
    final = sorted({r["as_at"] for r in rates if r["final"] == "true"})
    rates_status = "final" if final else ("provisional" if rates else "")
    closed = [r for r in status if r["state"] == "closed"]
    if final and closed:
        ok = final[-1] == closed[-1]["effective_date"]
        checks.append(Check("application_rates", "final as_at = status.csv closed date", ok,
                            f"final rates as at {final[-1]}; closed {closed[-1]['effective_date']}"))
    elif final:
        notes.append(f"final rates as at {final[-1]} were read, but status.csv is still {current}")

    roster = interim["project_roster"]
    try:
        recovery = {c: lookup.classification_rule(root, release, c)["subsidy_recovery"]
                    for c in sorted({r["classification"] for r in roster})}
    except lookup.PolicyLookupError as e:
        notes.append(f"projects.subsidy_recovery_status left blank: {e}")
        return rates_status, None, checks, notes
    pct = {r["project_name"]: r["subsidy_recovery_pct"] for r in interim["subsidy_recovery"]}
    bad = [f"{r['project_name']} ({r['classification']}: {recovery[r['classification']]}, "
           f"pct {pct.get(r['project_name'], 'none printed')})" for r in roster
           if (recovery[r["classification"]] == "per_project") != bool(pct.get(r["project_name"]))]
    checks.append(Check("projects", "subsidy_recovery_status agrees with press release Table 2",
                        not bad, f"disagree: {bad}" if bad else
                        f"{recovery} for {len(roster)} projects; per_project exactly where Table 2 "
                        f"prints a percentage"))
    return rates_status, recovery, checks, notes


def derived_dir(root, release):
    return root / "data" / "processed" / "derived" / release


def run(root, release, say=print):
    try:
        status = state.status_rows(root, release)
    except state.StateError as e:
        raise RunError(str(e))
    current = status[-1]["state"] if status else None
    if current not in LAUNCH_STATES:
        raise RunError(f"{release} is {current or 'no state'}; run handles launched or closed "
                       f"releases only")

    cat = catalogue.load(root)
    extracts, matches, match_notes = extract_all(root, release, cat)
    rates, rate_notes = extract_rates(root, release, cat, _strings(extracts["project_roster"].rows))
    match_notes += rate_notes
    if rates is not None:
        extracts["application_rates"] = rates
    interim, logs, checks, check_notes = validate(cat, extracts, matches)
    checks += keyed_checks(root, release, cat, interim)
    rates_status, recovery, state_checks, state_notes = release_state(root, release, current,
                                                                      status, interim)
    checks += state_checks
    check_notes += state_notes
    statuses, required_checks = required.check(root, release, current, cat.settings, interim)
    checks += required_checks
    if any(s.slot == "application_rates" and s.status == "logged_missing" for s in statuses):
        rates_status = "unpublished"

    folder = interim_dir(root, release)
    folder.mkdir(parents=True, exist_ok=True)
    for slot, e in extracts.items():
        write_csv(folder / f"{slot}.csv", e.columns + PROVENANCE, interim[slot])
    tables = {}
    if all(c.ok for c in checks):
        recovery_ref = (f"classification_rules {lookup.policy_id(root, release, 'classification_rules')}"
                        if recovery else "")
        tables = launch.build(release, status, interim, cat.tables, rates_status, recovery,
                              recovery_ref)
        if "application_rates" in interim:
            tables["application_rates"] = launch.application_rates(
                interim["application_rates"], cat.tables["application_rates"]["columns"])
        checks += check_tables(cat, tables)
        if all(c.ok for c in checks):
            derived = stage.build(root, release, cat, tables)
            checks += derived.checks
            check_notes += derived.notes
            checks += check_tables(cat, derived.tables)
            checks += freeze.compare_checks(root, release, tables, derived,
                                            {n: t["columns"] for n, t in cat.tables.items()})
    notes = [{"slot": "", "part": "", "project_name": "", "item": "note", "value": n,
              "source_file": "", "source_ref": ""} for n in match_notes + check_notes]
    write_csv(folder / "extraction_log.csv", LOG_COLUMNS, logs + notes)
    write_csv(folder / "checks.csv", ["slot", "rule", "ok", "detail"],
              [{"slot": c.slot, "rule": c.rule, "ok": "pass" if c.ok else "FAIL",
                "detail": c.detail} for c in checks])
    write_csv(folder / "required_slots.csv", ["state", "slot", "status", "detail"],
              [{"state": current, "slot": s.slot, "status": s.status, "detail": s.detail}
               for s in statuses])

    failed = [c for c in checks if not c.ok]
    for c in checks:
        say(f"  {'pass' if c.ok else 'FAIL'}  {c.slot}: {c.rule}: {c.detail}")
    for n in match_notes + check_notes:
        say(f"  note  {n}")
    if failed:
        say(f"run {release}: {len(failed)} check(s) failed; data/processed/{release}/ not written")
        return 1
    out = processed_dir(root, release)
    out.mkdir(parents=True, exist_ok=True)
    for name in LAUNCH_TABLES + [t for t in RATE_SLOTS if t in tables]:
        write_csv(out / f"{name}.csv", cat.tables[name]["columns"], tables[name])
        say(f"  wrote data/processed/{release}/{name}.csv ({len(tables[name])} rows)")
    dout = derived_dir(root, release)
    dout.mkdir(parents=True, exist_ok=True)
    for name in stage.DERIVED_TABLES:
        write_csv(dout / f"{name}.csv", cat.tables[name]["columns"], derived.tables[name])
        say(f"  wrote data/processed/derived/{release}/{name}.csv "
            f"({len(derived.tables[name])} rows)")
    write_csv(folder / "walk_to_mrt_detail.csv", derived.walk_columns, derived.walk_detail)
    write_csv(folder / "derived_inputs.csv", inputs.INPUT_COLUMNS, derived.input_rows)
    if (folder / "site_location_proposed.csv").exists():
        check_map.build(root, release, say)
    for s in statuses:
        say(f"  {s.status:<14} {s.slot}: {s.detail}")
    missing = [s.slot for s in statuses if s.status == "missing"]
    if missing:
        say(f"run {release}: {len(checks)} checks passed; NOT READY for site build ({current}): "
            f"missing {missing}")
        return 2
    say(f"run {release}: OK, {len(checks)} checks passed; every slot required when {current} "
        f"is filled or logged missing")
    return 0
