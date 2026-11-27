"""Checks of application_rates against the launch slots that slots.yaml rules can't express.

units_match_supply (slots.yaml rule): for each rate-page row (per as_at), the printed Number
of Units equals supply_pricing's units summed over the projects the row's town cell names
and the flat types its pool covers (`pools` maps the flat type printed, or the section where
none is printed, to supply_pricing flat types; every variant and lease of those types
counts). And every supply project x flat type that a pool covers is in exactly one row of
each as_at: no project is left out or counted twice.
"""
from collections import Counter, defaultdict


def _int(value):
    return int(str(value).replace(",", ""))


def units_match_supply(slot, rule, rows, slots):
    supply = slots.get(rule["target_slot"])
    if supply is None:
        return False, f"target slot {rule['target_slot']} not filled"
    pools = rule["pools"]
    units = defaultdict(int)
    for r in supply:
        units[(r["project_name"], r["flat_type"])] += _int(r["units"])
    pooled = {t for types in pools.values() for t in types}
    expected = {k for k in units if k[1] in pooled}

    problems, checked = [], 0
    by_as_at = defaultdict(dict)
    for r in rows:
        if r["is_median"] == "true":
            continue
        key = (r["section"], r["town"], r["flat_type_printed"])
        by_as_at[r["as_at"]].setdefault(key, r)       # one per table row, not per group
    for as_at, table_rows in sorted(by_as_at.items()):
        covered = Counter()
        for (section, town, printed), r in table_rows.items():
            pool = printed or section
            types = pools.get(pool)
            if types is None:
                problems.append(f"{as_at} {town} {pool!r}: no pool in slots.yaml")
                continue
            names = [n for n in r["project_names"].split("; ") if n]
            total = sum(units[(n, t)] for n in names for t in types)
            covered.update((n, t) for n in names for t in types if (n, t) in units)
            checked += 1
            if total != _int(r["units"]):
                problems.append(f"{as_at} {town} {pool}: {r['units']} units printed, supply_pricing "
                                f"sums to {total} for {names} x {types}")
        missing = sorted(expected - set(covered))
        twice = sorted(k for k, n in covered.items() if n > 1)
        if missing:
            problems.append(f"{as_at}: supply in no rate row: {missing}")
        if twice:
            problems.append(f"{as_at}: supply in more than one rate row: {twice}")
    if not by_as_at:
        return False, "no rate rows"
    return not problems, "; ".join(problems) or (
        f"{checked} rows over {len(by_as_at)} as_at date(s) equal supply_pricing; every supply "
        f"project x flat type in exactly one row")
