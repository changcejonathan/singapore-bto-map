"""The validation rules named in config/slots.yaml, applied to filled slots.

Each rule function takes (slot, rule, rows, slots) and returns (ok, detail). Values are
compared as written to the interim CSVs (booleans as 'true'/'false'), and blank values are
skipped by the per-value rules: a blank means "not stated", which only `required_if` and
the schema's `required` flag judge.

covers means the two slots hold the same keys (each filtered by `where`, applied to every
slot that has the field): nothing in one is missing from the other.
"""
import re
from collections import Counter, defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class Check:
    slot: str
    rule: str
    ok: bool
    detail: str


def _filtered(rows, where):
    for field, allowed in (where or {}).items():
        rows = [r for r in rows if field not in r or r[field] in allowed]
    return rows


def _key(row, fields):
    return tuple(str(row[f]) for f in fields)


def _set(value):
    return str(value) != ""


def unique_key(slot, rule, rows, slots):
    counts = Counter(_key(r, rule["fields"]) for r in rows)
    dupes = [k for k, n in counts.items() if n > 1]
    return not dupes, f"duplicate keys {dupes}" if dupes else f"{len(rows)} rows, keys unique"


def positive_int(slot, rule, rows, slots):
    f = rule["field"]
    bad = [r[f] for r in rows if _set(r[f]) and not (re.fullmatch(r"\d+", str(r[f])) and int(r[f]) > 0)]
    return not bad, f"not a positive integer: {bad}" if bad else "all positive integers"


def range_(slot, rule, rows, slots):
    f = rule["field"]
    bad = [r[f] for r in rows if _set(r[f]) and not rule["min"] <= float(r[f]) <= rule["max"]]
    return not bad, (f"outside {rule['min']}..{rule['max']}: {bad}" if bad
                     else f"within {rule['min']}..{rule['max']}")


def min_le_max(slot, rule, rows, slots):
    lo, hi = rule["min"], rule["max"]
    bad = [(r[lo], r[hi]) for r in rows if _set(r[lo]) and _set(r[hi])
           and float(r[lo]) > float(r[hi])]
    return not bad, f"{lo} > {hi}: {bad}" if bad else f"{lo} <= {hi}"


def pattern(slot, rule, rows, slots):
    f, rx = rule["field"], re.compile(rule["regex"])
    bad = [r[f] for r in rows if _set(r[f]) and not rx.fullmatch(str(r[f]))]
    return not bad, (f"don't match {rule['regex']!r}: {bad}" if bad
                     else f"all match {rule['regex']!r}")


def plain_text(slot, rule, rows, slots):
    """A text field that must read as prose: none of the `forbid` regexes (figures or
    table words that would mean a parser swallowed a table) and at most max_length chars."""
    f, forbid = rule["field"], [re.compile(x) for x in rule["forbid"]]
    bad = []
    for r in rows:
        text = str(r[f])
        hits = [rx.pattern for rx in forbid if rx.search(text)]
        if hits or len(text) > rule["max_length"]:
            bad.append(f"{r.get('project_name', '')} {r.get('flat_type', '')}: "
                       f"{len(text)} chars" + (f", contains {hits}" if hits else ""))
    return not bad, ("; ".join(bad) if bad else
                     f"no forbidden text, all within {rule['max_length']} chars")


def required_if(slot, rule, rows, slots):
    when = str(rule["when_value"]).lower()
    bad = [r for r in rows if str(r[rule["when_field"]]).lower() == when and not _set(r[rule["field"]])]
    return not bad, (f"{len(bad)} rows with {rule['when_field']}={when} and blank {rule['field']}"
                     if bad else f"filled wherever {rule['when_field']}={when}")


def required_unless(slot, rule, rows, slots):
    """The field is filled on every row except where when_field equals when_value (there it
    may be blank): e.g. application_rates.applicant_group outside the CCA section."""
    when = str(rule["when_value"]).lower()
    bad = [r for r in rows if str(r[rule["when_field"]]).lower() != when and not _set(r[rule["field"]])]
    return not bad, (f"{len(bad)} rows with {rule['when_field']} other than {rule['when_value']} "
                     f"and blank {rule['field']}" if bad
                     else f"filled wherever {rule['when_field']} isn't {rule['when_value']}")


def covers(slot, rule, rows, slots):
    target = slots.get(rule["target_slot"])
    if target is None:
        return False, f"target slot {rule['target_slot']} not filled"
    mine = {_key(r, rule["fields"]) for r in _filtered(rows, rule.get("where"))}
    theirs = {_key(r, rule["target_fields"]) for r in _filtered(target, rule.get("where"))}
    if mine != theirs:
        return False, (f"only in {slot}: {sorted(mine - theirs)}; "
                       f"only in {rule['target_slot']}: {sorted(theirs - mine)}")
    return True, f"same {len(mine)} keys as {rule['target_slot']}"


def sum_equals(slot, rule, rows, slots):
    target = slots.get(rule["target_slot"])
    if target is None:
        return False, f"target slot {rule['target_slot']} not filled"
    group = rule["group_by"]
    stated = defaultdict(set)
    for r in _filtered(rows, rule.get("where")):
        stated[_key(r, group)].add(int(r[rule["field"]]))
    summed = Counter()
    for r in target:
        summed[_key(r, group)] += int(r[rule["target_field"]])
    problems, passes = [], []
    for k, values in sorted(stated.items()):
        if len(values) != 1:
            problems.append(f"{k}: {rule['field']} differs between rows: {sorted(values)}")
        elif values != {summed.get(k, 0)}:
            problems.append(f"{k}: {rule['field']} {min(values)} != {rule['target_slot']} "
                            f"{rule['target_field']} sum {summed.get(k, 0)}")
        else:
            passes.append(f"{k}: {min(values)}")
    return not problems, "; ".join(problems or passes)


def sums_match(slot, rule, rows, slots):
    """Rows here are parts: sum `field` per group_by key (after `where`) and the target's
    `target_field` per the same key, and require equal sums both ways (a key on one side only
    fails). `scope` (optional, a sub-list of group_by) limits the target to keys whose scope
    fields appear here, e.g. only projects that have rows, so a part-keyed file is reported
    as missing by the required-slot check, not as a mismatch here."""
    target = slots.get(rule["target_slot"])
    if target is None:
        return False, f"target slot {rule['target_slot']} not filled"
    group, scope = rule["group_by"], rule.get("scope") or []
    mine, theirs = Counter(), Counter()
    for r in _filtered(rows, rule.get("where")):
        mine[_key(r, group)] += int(r[rule["field"]])
    in_scope = {_key(r, scope) for r in rows}
    for r in target:
        if not scope or _key(r, scope) in in_scope:
            theirs[_key(r, group)] += int(r[rule["target_field"]])
    problems = [f"{k}: {mine.get(k, 0)} here, {theirs.get(k, 0)} in {rule['target_slot']}"
                for k in sorted(set(mine) | set(theirs)) if mine.get(k, 0) != theirs.get(k, 0)]
    return not problems, ("; ".join(problems) if problems else
                          f"{len(mine)} groups equal {rule['target_slot']} both ways "
                          f"(total {sum(mine.values())})")


def references(slot, rule, rows, slots):
    """Every key here exists in the target slot (one way, unlike covers)."""
    target = slots.get(rule["target_slot"])
    if target is None:
        return False, f"target slot {rule['target_slot']} not filled"
    theirs = {_key(r, rule["target_fields"]) for r in target}
    missing = sorted({_key(r, rule["fields"]) for r in _filtered(rows, rule.get("where"))} - theirs)
    return not missing, (f"not in {rule['target_slot']}: {missing}" if missing
                         else f"every key is in {rule['target_slot']}")


def consistent_within(slot, rule, rows, slots):
    """One value of `field` per group (e.g. every project in a release prints the same
    income ceiling for a category)."""
    f, values = rule["field"], defaultdict(set)
    for r in _filtered(rows, rule.get("where")):
        if _set(r[f]):
            values[_key(r, rule["group_by"])].add(str(r[f]))
    bad = {k: sorted(v) for k, v in values.items() if len(v) > 1}
    return not bad, (f"differs within groups: {bad}" if bad
                     else f"one value per group in {len(values)} groups")


def sum_to(slot, rule, rows, slots):
    """Within each group the filled values of `field` add up to `total` (blank = NA)."""
    f, sums = rule["field"], defaultdict(int)
    for r in _filtered(rows, rule.get("where")):
        sums[_key(r, rule["group_by"])] += int(r[f]) if _set(r[f]) else 0
    bad = {k: v for k, v in sums.items() if v != rule["total"]}
    return not bad, (f"sums != {rule['total']}: {bad}" if bad
                     else f"{len(sums)} groups each sum to {rule['total']}")


def contiguous_bands(slot, rule, rows, slots):
    """Income bands in band order: only the first may have a blank min ('Not more than'),
    and each band's min is the previous band's max + 1."""
    lo, hi, problems, groups = rule["min"], rule["max"], [], defaultdict(list)
    for r in rows:
        groups[_key(r, rule["group_by"])].append(r)
    for k, band in groups.items():
        band = sorted(band, key=lambda r: int(r["band_seq"]))
        for i, r in enumerate(band):
            if not _set(r[lo]):
                if i:
                    problems.append(f"{k} band {r['band_seq']}: blank {lo} after the first band")
            elif i == 0:
                pass
            elif int(r[lo]) != int(band[i - 1][hi]) + 1:
                problems.append(f"{k} band {r['band_seq']}: {lo} {r[lo]} != previous {hi} "
                                f"{band[i - 1][hi]} + 1")
            if _set(r[lo]) and int(r[lo]) > int(r[hi]):
                problems.append(f"{k} band {r['band_seq']}: {lo} > {hi}")
    return not problems, "; ".join(problems) or f"{len(groups)} band tables contiguous"


def sequence(slot, rule, rows, slots):
    """Field form: within each policy_id, `field` takes exactly `values`, each once."""
    f, want, got = rule["field"], list(rule["values"]), defaultdict(list)
    for r in rows:
        got[r.get("policy_id", "")].append(str(r[f]))
    bad = {k: v for k, v in got.items() if sorted(v) != sorted(want)}
    return not bad, (f"expected each of {want} once: {bad}" if bad
                     else f"{len(got)} groups hold {want}")


def point_in_polygon(slot, rule, rows, slots):
    """The point (rule lat, lon) lies inside the row's outline (a GeoJSON Polygon or
    MultiPolygon, as a dict or JSON text): inside any ring of a MultiPolygon passes."""
    import json

    from pipeline import geo
    bad = []
    for r in rows:
        shape = r[rule["polygon"]]
        if not _set(r[rule["lat"]]) or not shape:
            continue
        shape = json.loads(shape) if isinstance(shape, str) else shape
        if not geo.contains(shape, float(r[rule["lon"]]), float(r[rule["lat"]])):
            bad.append(r.get("project_name", ""))
    return not bad, f"outside the outline: {bad}" if bad else f"{len(rows)} points inside"


RULES = {"unique_key": unique_key, "positive_int": positive_int, "range": range_,
         "min_le_max": min_le_max, "pattern": pattern, "plain_text": plain_text,
         "required_if": required_if, "required_unless": required_unless,
         "covers": covers, "sum_equals": sum_equals, "sums_match": sums_match,
         "references": references,
         "consistent_within": consistent_within, "sum_to": sum_to,
         "contiguous_bands": contiguous_bands, "sequence": sequence,
         "point_in_polygon": point_in_polygon}
# Rules on a signature part are enforced where that part is read (the extractor).
IN_EXTRACTOR = {"sequence"}


def check_schema(slot, schema, rows):
    """The schema's own rules: required fields filled, enum values allowed."""
    out = []
    for field, spec in schema.items():
        if spec.get("required"):
            blank = sum(1 for r in rows if not _set(r.get(field, "")))
            out.append(Check(slot, f"required {field}", blank == 0,
                             f"{blank} blank" if blank else "all filled"))
        if spec.get("type") == "enum":
            bad = sorted({str(r[field]) for r in rows if _set(r.get(field, ""))} - set(spec["allowed"]))
            out.append(Check(slot, f"allowed {field}", not bad,
                             f"not allowed: {bad}" if bad else "all allowed"))
    return out


def rule_label(rule):
    params = [str(rule[k]) for k in ("field", "fields", "min", "max", "target_slot") if k in rule]
    return " ".join([rule["rule"]] + params)


def run_slot_rules(name, slot_spec, rows, slots, custom):
    """Every validation rule of one slot. `custom` maps rule names that need more than the
    slot rows (e.g. `matches`) to functions with the same signature as the rules here."""
    out = check_schema(name, slot_spec.get("schema") or {}, rows)
    for rule in slot_spec.get("validation") or []:
        label = rule_label(rule)
        if rule["rule"] in IN_EXTRACTOR and "part" in rule:
            out.append(Check(name, label, True, f"enforced in the extractor ({rule['part']})"))
            continue
        fn = custom.get(rule["rule"]) or RULES.get(rule["rule"])
        if fn is None:
            out.append(Check(name, label, False, "rule not implemented"))
            continue
        ok, detail = fn(name, rule, rows, slots)
        out.append(Check(name, label, ok, detail))
    return out
