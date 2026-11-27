"""Checks across the launch slots that slots.yaml rules can't express alone.

- classification: Annex A's section rows and press release Table 2 agree with Table 1;
- matches (comparables vs press release Table 3): each Table 3 row's range equals the Annex
  A range of every project its Project cell names that has that flat type, and '-' means
  none of them has comparables (or Annex A doesn't compare that flat type);
- the checks each extractor logged as passed (row counts, lease lists, both price sets,
  page-break continuations).

The unit total against the press release is the project_roster sum_equals rule.
"""
import re

from pipeline.extractors.common import money, strip_markers
from pipeline.validate.rules import Check

SECTION = re.compile(r"(Standard|Plus|Prime) Projects?")
PR_RESALE = re.compile(r"\$([\d,]+)\s*;?\s*-\s*\$([\d,]+)")


def classification(interim, logs):
    roster = {r["project_name"]: r["classification"] for r in interim["project_roster"]}
    sections = {l["project_name"]: l["value"] for l in logs
                if l["slot"] == "supply_pricing" and l["item"] == "section"}
    out = []
    bad = {p: (c, sections.get(p)) for p, c in roster.items() if sections.get(p) != c}
    out.append(Check("supply_pricing", "Annex A sections = Table 1 classification", not bad,
                     f"differ: {bad}" if bad else f"{len(roster)} projects agree"))
    sub = {r["project_name"]: r["classification"] for r in interim["subsidy_recovery"]}
    bad = {p: (c, roster.get(p)) for p, c in sub.items() if roster.get(p) != c}
    out.append(Check("subsidy_recovery", "Table 2 classification = Table 1", not bad,
                     f"differ: {bad}" if bad else f"{len(sub)} projects agree"))
    return out


def pr_table3_matches(slot_match, interim, allowed):
    """(ok, detail, notes) for the comparables cross-check against press release Table 3."""
    m = slot_match.one("press_release_table3")
    rows = m.table.rows
    header = [h.lower() for h in rows[0]]

    def col(name):
        hits = [i for i, h in enumerate(header) if name.lower() in h]
        if len(hits) != 1:
            raise ValueError(f"Table 3 column {name!r}: {len(hits)} matches in {rows[0]}")
        return hits[0]

    town_c, proj_c, type_c, resale_c = (col("Town"), col("Project"), col("Flat Type"),
                                        col("Transacted Prices"))
    roster = interim["project_roster"]
    town_of = {r["project_name"]: r["town"] for r in roster}
    annex = {(r["project_name"], r["flat_type"]): r for r in interim["hdb_resale_comparables"]}
    offered = {(r["project_name"], r["flat_type"]) for r in interim["supply_pricing"]}

    problems, notes, seen = [], [], set()
    for r in rows[1:]:
        if SECTION.fullmatch(r[0]):
            continue
        town, flat_type, cell = r[town_c], strip_markers(r[type_c])[0], r[resale_c]
        if flat_type not in allowed:
            notes.append(f"Table 3 {town} {flat_type}: not a compared flat type, skipped")
            continue
        # The projects a row covers are the ones its Project cell names (2026-06 merges a
        # town's projects into one cell; 2026-02 gives Tampines Bliss and Nova their own rows).
        named = [n for n in town_of if n in r[proj_c]]
        if not named:
            named = [n for n, t in town_of.items() if t == town and (n, flat_type) in offered]
            notes.append(f"Table 3 {town} {flat_type}: Project cell {r[proj_c]!r} names no "
                         f"project; checked against {named}, the town's projects offering it")
        key = (town, flat_type, tuple(named))
        rows_a = [annex[(n, flat_type)] for n in named if (n, flat_type) in annex]
        seen |= {(n, flat_type) for n in named}
        if cell == "-":
            with_prices = [a["project_name"] for a in rows_a if a["no_comparables"] != "true"]
            if with_prices:
                problems.append(f"{key}: Table 3 '-' but Annex A has prices for {with_prices}")
            if not rows_a:
                if not any((n, flat_type) in offered for n in named):
                    problems.append(f"{key}: in Table 3 but no named project offers it")
                notes.append(f"{key[:2]}: Table 3 '-'; Annex A doesn't list this flat type")
            continue
        pm = PR_RESALE.fullmatch(cell)
        if not pm:
            problems.append(f"{key}: unreadable Table 3 cell {cell!r}")
            continue
        if not re.fullmatch(r"\$[\d,]+ - \$[\d,]+", cell):
            notes.append(f"{key[:2]}: Table 3 prints {cell!r} (stray characters ignored)")
        printed = (money(pm.group(1)), money(pm.group(2)))
        if not rows_a:
            problems.append(f"{key}: Table 3 prints {cell!r}, Annex A has no row")
        for a in rows_a:
            got = (a["resale_price_min"], a["resale_price_max"])
            if a["no_comparables"] == "true" or tuple(int(x) for x in got) != printed:
                problems.append(f"{key}: Table 3 {printed} != Annex A {a['project_name']} {got}")
    missing = sorted(set(annex) - seen)
    if missing:
        problems.append(f"Annex A project x flat types missing from Table 3: {missing}")
    detail = "; ".join(problems) or f"all {len(annex)} Annex A project x flat type rows agree"
    return not problems, detail, notes


def extractor_passes(logs):
    return [Check(l["slot"], l["item"].removeprefix("check: "), True,
                  f"{l['project_name'] + ': ' if l['project_name'] else ''}{l['value']} "
                  f"({l['source_file']} {l['source_ref']})")
            for l in logs if l["item"].startswith("check: ")]
