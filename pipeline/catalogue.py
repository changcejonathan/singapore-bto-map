"""The information catalogue: config/slots.yaml, the catalogue keys of settings.yaml and
config/panel_facts.csv, read and checked for structure.

load() checks that the three files are well formed and agree with each other.
match_slot() finds a slot's signature parts in a release's documents.
"""
import re
from dataclasses import dataclass
from fractions import Fraction

import yaml

from pipeline.config import load_settings
from pipeline.documents import TABLE_MARK, squash
from pipeline.sources import read_csv

SOURCES = {"extracted", "keyed", "computed"}
DOMAINS = {"release", "policy"}
ROLES = {"primary", "labels", "cross_check", "logged_only"}
KINDS = {"html_table", "pdf_table", "text", "html_lines"}
# site: built by build-site only, for the page (block 6); never a CSV.
TABLE_GROUPS = {"release", "policy", "curated", "derived", "site"}
SLOT_KEYS = {"source", "domain", "record", "schema", "signature", "validation"}
FIELD_KEYS = {"type", "unit", "required", "allowed", "notes"}
PART_KEYS = {"part", "role", "document", "kind", "title", "heading", "pattern", "exclude_title",
             "columns", "optional_columns", "row_labels", "header_rows_max", "spans_pages",
             "leases", "town_separator", "after_part", "notes"}
DOCUMENT_KEYS = {"stage", "first_page", "notes"}
PART_REGEXES = ("title", "heading", "pattern", "exclude_title", "row_labels", "town_separator")
PART_LOCATORS = ("title", "heading", "pattern", "columns")

# rule -> (required params, params naming this slot's fields, params naming lists of them)
RULES = {
    "unique_key":        ({"fields"}, (), ("fields",)),
    "positive_int":      ({"field"}, ("field",), ()),
    "range":             ({"field", "min", "max"}, ("field",), ()),
    "min_le_max":        ({"min", "max"}, ("min", "max"), ()),
    "pattern":           ({"field", "regex"}, ("field",), ()),
    "plain_text":        ({"field", "forbid", "max_length"}, ("field",), ()),
    "required_if":       ({"field", "when_field", "when_value"}, ("field", "when_field"), ()),
    "required_unless":   ({"field", "when_field", "when_value"}, ("field", "when_field"), ()),
    "units_match_supply": ({"target_slot", "pools"}, (), ()),
    "sequence":          ({"values"}, ("field",), ()),
    "matches":           ({"fields"}, (), ("fields",)),
    "covers":            ({"fields", "target_slot", "target_fields"}, (), ("fields",)),
    "references":        ({"fields", "target_slot", "target_fields"}, (), ("fields",)),
    "sum_equals":        ({"field", "target_slot", "target_field", "group_by"}, ("field",), ()),
    "sums_match":        ({"field", "target_slot", "target_field", "group_by"}, ("field",), ()),
    "consistent_within": ({"field", "group_by"}, ("field",), ("group_by",)),
    "sum_to":            ({"field", "group_by", "total"}, ("field",), ("group_by",)),
    "contiguous_bands":  ({"min", "max", "group_by"}, ("min", "max"), ("group_by",)),
    "quote_in_source":   ({"field"}, ("field",), ()),
    "point_in_polygon":  ({"lat", "lon", "polygon"}, ("lat", "lon", "polygon"), ()),
}
RULE_OPTIONAL = {"where", "notes", "part", "field", "target_part", "scope"}

# wording: the exact text the page shows (block 6). Blank means the page shows panel_label.
# A template fills {name} placeholders from the data; a value map is `value => text` parts
# separated by ` || `. approval: `approved <by whom, when>` or `not approved` (user, 2026-11-07).
PANEL_COLUMNS = ["fact_id", "panel_label", "source_table", "source_field", "states", "format",
                 "units", "notes", "wording", "approval"]
FORMATS = {"text", "int", "sgd", "sgd_range", "percent", "years", "months_text", "sqm_text",
           "minutes", "date", "ratio", "badge", "point", "polygon", "line", "link", "ui_text"}
# ui_text rows are page wording that shows no data value: no source_table or source_field.
UI_TEXT = "ui_text"
APPROVAL = re.compile(r"not approved|approved \S.*")
PLACEHOLDER = re.compile(r"\{([a-z_][a-z0-9_]*)\}")
SNAKE = re.compile(r"[a-z][a-z0-9]*(_[a-z0-9]+)*")
FRACTION = re.compile(r"(\d+)/(\d+)")


class CatalogueError(Exception):
    pass


@dataclass(frozen=True)
class Catalogue:
    slots: dict
    tables: dict
    settings: dict
    panel_facts: list
    documents: dict = None      # slots.yaml `documents:`: role -> {stage, first_page}


def slots_path(root):
    return root / "config" / "slots.yaml"


def panel_facts_path(root):
    return root / "config" / "panel_facts.csv"


def curated_path(root, table):
    return root / "data" / "curated" / f"{table}.csv"


def load(root):
    """The checked catalogue, or raise CatalogueError listing every problem."""
    catalogue, problems = _read(root)
    if problems:
        raise CatalogueError("\n".join(problems))
    return catalogue


def validate(root):
    """Every problem in the three catalogue files, as strings."""
    return _read(root)[1]


def _read(root):
    problems = []
    try:
        with open(slots_path(root), encoding="utf-8") as f:
            doc = yaml.safe_load(f) or {}
    except FileNotFoundError:
        return None, [f"{slots_path(root)}: missing"]
    settings = load_settings(root)
    try:
        columns, facts = read_csv(panel_facts_path(root))
    except FileNotFoundError:
        columns, facts = PANEL_COLUMNS, []
        problems.append(f"{panel_facts_path(root)}: missing")

    slots, tables = doc.get("slots") or {}, doc.get("tables") or {}
    roles = doc.get("documents") or {}
    types, units = set(doc.get("types") or []), set(doc.get("units") or [])
    for key in ("provenance_fields", "types", "units", "documents", "slots", "tables"):
        if key not in doc:
            problems.append(f"slots.yaml: missing top-level key {key!r}")
    problems += _check_documents(roles, settings)
    for name, slot in slots.items():
        problems += _check_slot(name, slot, slots, types, units)
    slot_types, type_problems = _slot_field_types(slots, types)
    problems += type_problems
    for name, table in tables.items():
        problems += _check_table(name, table)
        problems += _check_table_types(name, table, types, slot_types)
        if table.get("group") == "curated":
            problems += _check_curated_header(root, name, table)
    problems += _check_settings(settings, slots)
    if columns != PANEL_COLUMNS:
        problems.append(f"panel_facts.csv: columns are {columns}, expected {PANEL_COLUMNS}")
    else:
        problems += _check_panel_facts(facts, tables, settings.get("states") or [], units)
    return Catalogue(slots, tables, settings, facts, roles), problems


def _check_documents(roles, settings):
    if not isinstance(roles, dict):
        return ["slots.yaml documents: not a mapping"]
    problems = []
    for name, spec in roles.items():
        where = f"slots.yaml documents.{name}"
        if not isinstance(spec, dict):
            problems.append(f"{where}: not a mapping")
            continue
        problems += [f"{where}: unknown key {k!r}" for k in sorted(set(spec) - DOCUMENT_KEYS)]
        if spec.get("stage") not in (settings.get("stages") or []):
            problems.append(f"{where}: stage {spec.get('stage')!r} not in settings.yaml stages")
        if not spec.get("first_page"):
            problems.append(f"{where}: missing 'first_page'")
        else:
            problems += _check_regex(f"{where} first_page", spec["first_page"])
    return problems


def slot_fields(slot):
    """Field names of a slot: its record schema plus any release-level fields."""
    return set(slot.get("schema") or {}) | set(slot.get("release_fields") or {})


# ---------------------------------------------------------------- slots.yaml

def _check_slot(name, slot, slots, types, units):
    where = f"slots.yaml {name}"
    if not isinstance(slot, dict):
        return [f"{where}: not a mapping"]
    problems = [f"{where}: missing {k!r}" for k in sorted(SLOT_KEYS - set(slot))]
    problems += [f"{where}: unknown key {k!r}" for k in sorted(set(slot) - SLOT_KEYS - {"release_fields"})]
    if slot.get("source") not in SOURCES:
        problems.append(f"{where}: source {slot.get('source')!r} not one of {sorted(SOURCES)}")
    if slot.get("domain") not in DOMAINS:
        problems.append(f"{where}: domain {slot.get('domain')!r} not one of {sorted(DOMAINS)}")
    if not slot.get("schema"):
        problems.append(f"{where}: empty schema")
    for group in ("schema", "release_fields"):
        for field, spec in (slot.get(group) or {}).items():
            problems += _check_field(f"{where}.{field}", spec, types, units)

    signature = slot.get("signature")
    if not isinstance(signature, list):
        problems.append(f"{where}: signature must be a list")
        signature = []
    if slot.get("source") == "extracted" and not signature:
        problems.append(f"{where}: extracted slot has no signature")
    if slot.get("source") in ("keyed", "computed") and signature:
        problems.append(f"{where}: {slot['source']} slot must have no signature")
    parts = set()
    for part in signature:
        problems += _check_part(where, part, parts)
        if isinstance(part, dict) and part.get("after_part") and part["after_part"] not in parts - {part.get("part")}:
            problems.append(f"{where} signature {part.get('part')}: after_part "
                            f"{part['after_part']!r} is not an earlier part of this slot")

    rules = slot.get("validation")
    if not isinstance(rules, list):
        return problems + [f"{where}: validation must be a list"]
    for rule in rules:
        problems += _check_rule(where, rule, slot, slots, parts)
    return problems


def _check_field(where, spec, types, units):
    if not isinstance(spec, dict):
        return [f"{where}: not a mapping"]
    problems = [f"{where}: unknown key {k!r}" for k in sorted(set(spec) - FIELD_KEYS)]
    if spec.get("type") not in types:
        problems.append(f"{where}: type {spec.get('type')!r} not in types")
    if "unit" in spec and spec["unit"] not in units:
        problems.append(f"{where}: unit {spec['unit']!r} not in units")
    if not isinstance(spec.get("required"), bool):
        problems.append(f"{where}: required must be true or false")
    if spec.get("type") == "enum":
        if not spec.get("allowed") or not isinstance(spec["allowed"], list):
            problems.append(f"{where}: enum needs a non-empty allowed list")
    elif "allowed" in spec:
        problems.append(f"{where}: allowed is only for enum fields")
    return problems


def _check_part(where, part, parts):
    if not isinstance(part, dict):
        return [f"{where}: signature part is not a mapping"]
    name = part.get("part")
    where = f"{where} signature {name}"
    problems = [f"{where}: unknown key {k!r}" for k in sorted(set(part) - PART_KEYS)]
    if not name:
        problems.append(f"{where}: missing 'part'")
    elif name in parts:
        problems.append(f"{where}: duplicate part name")
    parts.add(name)
    if part.get("role") not in ROLES:
        problems.append(f"{where}: role {part.get('role')!r} not one of {sorted(ROLES)}")
    if part.get("kind") not in KINDS:
        problems.append(f"{where}: kind {part.get('kind')!r} not one of {sorted(KINDS)}")
    if not part.get("document"):
        problems.append(f"{where}: missing 'document'")
    if not any(part.get(k) for k in PART_LOCATORS):
        problems.append(f"{where}: needs one of {list(PART_LOCATORS)}")
    for key in PART_REGEXES:
        if key in part:
            problems += _check_regex(f"{where} {key}", part[key])
    for key in ("columns", "optional_columns"):
        if key in part and not (isinstance(part[key], list) and part[key]
                                and all(isinstance(c, str) and c for c in part[key])):
            problems.append(f"{where}: {key} must be a non-empty list of strings")
    return problems


def _check_rule(where, rule, slot, slots, parts):
    if not isinstance(rule, dict) or "rule" not in rule:
        return [f"{where}: validation entry without 'rule'"]
    name = rule["rule"]
    where = f"{where} rule {name}"
    if name not in RULES:
        return [f"{where}: unknown rule (known: {sorted(RULES)})"]
    required, field_params, list_params = RULES[name]
    params = set(rule) - {"rule"}
    problems = [f"{where}: missing {p!r}" for p in sorted(required - params)]
    allowed = required | RULE_OPTIONAL | {"target_field", "target_fields", "target_slot"}
    problems += [f"{where}: unknown param {p!r}" for p in sorted(params - allowed)]

    fields = slot_fields(slot)
    named = [rule[p] for p in field_params if p in rule]
    named += [f for p in list_params for f in (rule.get(p) or [])]
    if name in ("sum_equals", "sums_match"):
        named += rule.get("group_by") or []
        named += rule.get("scope") or []
    named += list(rule.get("where") or {})
    problems += [f"{where}: no field {f!r} in this slot" for f in named if f not in fields]

    if "target_slot" in rule:
        target = slots.get(rule["target_slot"])
        if target is None:
            problems.append(f"{where}: no slot {rule['target_slot']!r}")
        else:
            wanted = [rule["target_field"]] if "target_field" in rule else []
            wanted += rule.get("target_fields") or []
            problems += [f"{where}: no field {f!r} in slot {rule['target_slot']}"
                         for f in wanted if f not in slot_fields(target)]
    for key in ("part", "target_part"):
        if key in rule and rule[key] not in parts:
            problems.append(f"{where}: no signature part {rule[key]!r} in this slot")
    if name == "pattern" and "regex" in rule:
        problems += _check_regex(f"{where} regex", rule["regex"])
    if name == "plain_text":
        for rx in rule.get("forbid") or []:
            problems += _check_regex(f"{where} forbid", rx)
        if not _positive_int(rule.get("max_length")):
            problems.append(f"{where}: max_length must be a positive integer")
    if name == "range" and {"min", "max"} <= params and not rule["min"] <= rule["max"]:
        problems.append(f"{where}: min {rule['min']} > max {rule['max']}")
    return problems


def _check_regex(where, value):
    try:
        re.compile(value)
    except (re.error, TypeError) as e:
        return [f"{where}: bad regex {value!r} ({e})"]
    return []


def _check_table(name, table):
    where = f"slots.yaml tables.{name}"
    if not isinstance(table, dict):
        return [f"{where}: not a mapping"]
    problems = []
    if table.get("group") not in TABLE_GROUPS:
        problems.append(f"{where}: group {table.get('group')!r} not one of {sorted(TABLE_GROUPS)}")
    columns, key = table.get("columns") or [], table.get("key") or []
    if not columns:
        problems.append(f"{where}: no columns")
    if len(set(columns)) != len(columns):
        problems.append(f"{where}: duplicate columns")
    if not key:
        problems.append(f"{where}: no key")
    problems += [f"{where}: key column {k!r} not in columns" for k in key if k not in columns]
    return problems


# Column types (2026-11-29, panel gap G1). A table column's type is declared once: by the slot
# schemas that hold a field of that name, or, for a column no slot declares (the derived
# tables' computed figures), by the table's own `types:` map in slots.yaml. build_site converts
# the site data by these types, never by a panel fact's display format.
NUMERIC_TYPES = {"int", "decimal"}


def _slot_field_types(slots, known=None):
    """({field: type} declared by the slot schemas (and release_fields), problems). A field
    name that the schemas declare numeric in one slot and non-numeric in another is a
    problem: its type would depend on which slot is read."""
    seen, problems = {}, []
    for name, slot in slots.items():
        if not isinstance(slot, dict):
            continue
        for part in ("schema", "release_fields"):
            for field, spec in (slot.get(part) or {}).items():
                t = spec.get("type") if isinstance(spec, dict) else None
                if t is None or (known is not None and t not in known):
                    continue                    # an unknown type is _check_field's problem
                seen.setdefault(field, {})[name] = t
    out = {}
    for field, by_slot in seen.items():
        kinds = {t in NUMERIC_TYPES for t in by_slot.values()}
        if len(kinds) > 1:
            problems.append(f"slots.yaml: field {field!r} is numeric in some slots and not in "
                            f"others: {by_slot}")
        numeric = [t for t in by_slot.values() if t in NUMERIC_TYPES]
        out[field] = ("decimal" if "decimal" in numeric else "int") if numeric else next(iter(by_slot.values()))
    return out, problems


def _check_table_types(name, table, types, slot_types):
    """A table's own `types:` may only declare its columns that no slot schema declares."""
    own = table.get("types") if isinstance(table, dict) else None
    if own is None:
        return []
    where = f"slots.yaml tables.{name}.types"
    if not isinstance(own, dict):
        return [f"{where}: not a mapping"]
    problems = []
    for col, t in own.items():
        if col not in (table.get("columns") or []):
            problems.append(f"{where}: {col!r} is not a column")
        if t not in types:
            problems.append(f"{where}: {col!r} type {t!r} not one of {sorted(types)}")
        if col in slot_types:
            problems.append(f"{where}: {col!r} is already declared by a slot schema "
                            f"({slot_types[col]}): declare a type once")
    return problems


def column_types(cat):
    """{(table, column): type} for every table column with a declared type (see above)."""
    slot_types, _ = _slot_field_types(cat.slots)
    out = {}
    for name, table in cat.tables.items():
        own = table.get("types") or {}
        for col in table.get("columns") or []:
            t = own.get(col) or slot_types.get(col)
            if t:
                out[(name, col)] = t
    return out


def _check_curated_header(root, name, table):
    """A curated file that exists must have exactly its table's columns."""
    path = curated_path(root, name)
    if not path.exists():
        return []
    columns, _ = read_csv(path)
    if columns != table.get("columns"):
        return [f"{path}: columns are {columns}, expected {table.get('columns')}"]
    return []


# ---------------------------------------------------------------- settings.yaml

def _check_settings(settings, slots):
    problems, states = [], settings.get("states") or []
    required = settings.get("required_slots")
    if not isinstance(required, dict):
        return ["settings.yaml: missing required_slots"]
    if list(required) != states:
        problems.append(f"settings.yaml required_slots: states {list(required)}, expected {states}")
    for state, names in {**required, **(settings.get("optional_slots") or {})}.items():
        if state not in states:
            problems.append(f"settings.yaml: unknown state {state!r}")
        problems += [f"settings.yaml {state}: unknown slot {n!r}" for n in names or [] if n not in slots]
    if not set(required.get("launched") or []) <= set(required.get("closed") or []):
        problems.append("settings.yaml required_slots: closed must include every launched slot")
    for name, in_states in (settings.get("may_be_logged_missing") or {}).items():
        for state in in_states:
            if name not in (required.get(state) or []):
                problems.append(f"settings.yaml may_be_logged_missing: {name} is not required in {state}")

    toggle = settings.get("toggle") or {}
    count = toggle.get("launched_count")
    if not (isinstance(count, int) and not isinstance(count, bool) and count > 0):
        problems.append(f"settings.yaml toggle.launched_count: {count!r} is not a positive integer")
    if not isinstance(toggle.get("include_preview"), bool):
        problems.append("settings.yaml toggle.include_preview must be true or false")

    problems += _check_tier_rule(settings.get("resale_tier_rule"))
    problems += _check_flat_type_map(settings.get("resale_flat_type_map"), slots)
    return problems


def _positive_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _check_tier_rule(rule):
    where = "settings.yaml resale_tier_rule"
    if not isinstance(rule, dict):
        return [f"{where}: missing"]
    problems = []
    tiers = rule.get("lease_tiers") or []
    if not (tiers and all(_positive_int(t) for t in tiers)
            and all(a > b for a, b in zip(tiers, tiers[1:]))):
        problems.append(f"{where}: lease_tiers {tiers!r} must be positive and strictly decreasing")
    for key in ("min_n", "window_months"):
        if not _positive_int(rule.get(key)):
            problems.append(f"{where}: {key} {rule.get(key)!r} is not a positive integer")
    m = FRACTION.fullmatch(str(rule.get("warn_share", "")))
    if not m or int(m.group(2)) == 0 or not 0 < Fraction(int(m.group(1)), int(m.group(2))) < 1:
        problems.append(f"{where}: warn_share {rule.get('warn_share')!r} must be a fraction a/b between 0 and 1")
    return problems


def _check_flat_type_map(entries, slots):
    where = "settings.yaml resale_flat_type_map"
    if not isinstance(entries, list):
        return [f"{where}: missing"]
    flat_types = (slots.get("supply_pricing", {}).get("schema", {})
                  .get("flat_type", {}).get("allowed") or [])
    problems, seen = [], []
    for e in entries:
        ft = e.get("flat_type")
        seen.append(ft)
        if ft not in flat_types:
            problems.append(f"{where}: {ft!r} is not a supply_pricing flat_type")
        if e.get("resale_flat_type") is None and not e.get("blank_reason"):
            problems.append(f"{where}: {ft!r} has no resale_flat_type and no blank_reason")
    if sorted(seen) != sorted(flat_types):
        problems.append(f"{where}: covers {sorted(seen)}, expected each of {sorted(flat_types)} once")
    return problems


# ---------------------------------------------------------------- panel_facts.csv

def _check_panel_facts(facts, tables, states, units):
    problems, seen = [], set()
    for line, row in enumerate(facts, start=2):
        where = f"panel_facts.csv line {line}"
        fid = row["fact_id"]
        if not SNAKE.fullmatch(fid):
            problems.append(f"{where}: fact_id {fid!r} is not snake_case")
        if fid in seen:
            problems.append(f"{where}: duplicate fact_id {fid!r}")
        seen.add(fid)
        if not row["panel_label"].strip():
            problems.append(f"{where}: empty panel_label")
        if not APPROVAL.fullmatch(row["approval"].strip()):
            problems.append(f"{where}: approval {row['approval']!r} is neither 'not approved' "
                            f"nor 'approved <by whom, when>'")
        if row["format"] == UI_TEXT:
            if row["source_table"] or row["source_field"]:
                problems.append(f"{where}: ui_text rows have no source_table or source_field")
            if not row["wording"].strip():
                problems.append(f"{where}: ui_text row without wording")
        else:
            table = tables.get(row["source_table"])
            if table is None:
                problems.append(f"{where}: unknown source_table {row['source_table']!r}")
            else:
                for field in _split(row["source_field"]):
                    if field not in table.get("columns", []):
                        problems.append(f"{where}: {row['source_table']} has no column {field!r}")
            if not _split(row["source_field"]):
                problems.append(f"{where}: empty source_field")
        problems += _check_wording(where, row["wording"])
        in_states = _split(row["states"])
        if not in_states:
            problems.append(f"{where}: no states")
        problems += [f"{where}: unknown state {s!r}" for s in in_states if s not in states]
        if row["format"] not in FORMATS:
            problems.append(f"{where}: format {row['format']!r} not one of {sorted(FORMATS)}")
        if row["units"] and row["units"] not in units:
            problems.append(f"{where}: units {row['units']!r} not in slots.yaml units")
    return problems


def _check_wording(where, wording):
    """A value map's parts each need `value => text`; braces must be {snake_case} placeholders."""
    problems = []
    parts = wording_parts(wording)
    if isinstance(parts, dict):
        if len(parts) != len(wording.split(" || ")):
            problems.append(f"{where}: wording value map has a part without ' => ' or a repeat")
        texts = parts.values()
    else:
        texts = [parts]
    for text in texts:
        stripped = PLACEHOLDER.sub("", text)
        if "{" in stripped or "}" in stripped:
            problems.append(f"{where}: wording has a brace that isn't a {{snake_case}} placeholder")
    return problems


def wording_parts(wording):
    """A value map's {value: text}, or the plain template string."""
    if " || " not in wording and " => " not in wording:
        return wording
    out = {}
    for part in wording.split(" || "):
        if " => " in part:
            value, text = part.split(" => ", 1)
            out[value.strip()] = text.strip()
    return out


def _split(value):
    return [v.strip() for v in (value or "").split(";") if v.strip()]


# ---------------------------------------------------------------- signature matching

class SignatureError(Exception):
    pass


@dataclass(frozen=True)
class Match:
    """Where one signature part was found."""
    slot: str
    part: str
    source_name: str        # the manifest source_name of the document
    file: str               # its file name
    ref: str                # e.g. 'p3', 'Table 2'
    text: str               # the matched title or sentence, whitespace collapsed
    groups: tuple = ()      # named regex groups as (name, value) pairs
    page: int | None = None         # PDF page of the title or sentence
    top: float | None = None        # y of the title on that page
    table_page: int | None = None   # PDF page of the table found below the title
    table_bbox: tuple | None = None
    table: object = None            # HtmlTable for html_table parts

    def group(self, name):
        return dict(self.groups).get(name)


def _ws_regex(pattern):
    """A signature regex (written against single-spaced text) that matches any whitespace."""
    return pattern.replace(" ", r"\s+")


def _header_text(rows, n):
    """Header text read down each column, then across: a header split over several rows
    ('Waiting' / 'Time @' / '(months)') stays together."""
    width = max((len(r) for r in rows[:n]), default=0)
    return squash(" ".join((r[i] or "") for i in range(width) for r in rows[:n] if i < len(r)))


def _has_columns(header, columns):
    header = header.lower()
    return all(squash(c).lower() in header for c in columns)


def _named(m):
    return tuple(sorted((k, squash(v)) for k, v in m.groupdict().items() if v is not None))


def _excluded(spec, text):
    """True if the part's exclude_title regex matches (e.g. 2026-02's SBF income-ceiling
    table, which must never be taken for the BTO one)."""
    return bool(spec.get("exclude_title") and re.search(spec["exclude_title"], text))


def _match_html_table(slot, spec, doc):
    title = re.compile(spec["title"]) if spec.get("title") else None
    rows_max = spec.get("header_rows_max", 2)
    out = []
    for t in doc.tables:
        m = title.search(t.title) if title else None
        if (title and not m) or _excluded(spec, t.title):
            continue
        if not _has_columns(_header_text(t.rows, rows_max), spec.get("columns") or []):
            continue
        ref = re.match(r"Table \d+", t.title)
        out.append(Match(slot, spec["part"], doc.name, doc.file,
                         ref.group(0) if ref else f"table {t.number}", t.title,
                         _named(m) if m else (), table=t))
    return out


def _tables_on(doc, number):
    return [t for t in doc.page(number).find_tables() if t.rows and len(t.rows[0].cells) > 1]


def _match_pdf_table(slot, spec, doc):
    title = re.compile(spec["title"])
    loose = re.compile(_ws_regex(spec["title"]), re.S)
    rows_max = spec.get("header_rows_max", 2)
    out = []
    for number, text in enumerate(doc.page_texts, start=1):
        if not title.search(squash(text)):
            continue
        page = doc.page(number)
        for hit in page.search(loose, regex=True):
            m = title.search(squash(hit["text"]))
            if not m or _excluded(spec, squash(hit["text"])):
                continue
            below = [t for t in _tables_on(doc, number) if t.bbox[1] >= hit["bottom"] - 2]
            found = None
            for table_page, tables in ((number, below),
                                       (number + 1, _tables_on(doc, number + 1)
                                        if number < len(doc.page_texts) else [])):
                if tables:
                    t = min(tables, key=lambda t: t.bbox[1])
                    found = (table_page, t)
                    break
            if found is None:
                continue
            table_page, t = found
            if not _has_columns(_header_text(t.extract(), rows_max), spec.get("columns") or []):
                continue
            out.append(Match(slot, spec["part"], doc.name, doc.file, f"p{number}",
                             squash(hit["text"]), _named(m), number, hit["top"],
                             table_page, tuple(t.bbox)))
    return out


def _match_text(slot, spec, doc):
    pattern = re.compile(spec["pattern"])
    if doc.kind == "html":
        return [Match(slot, spec["part"], doc.name, doc.file, "text", m.group(0), _named(m))
                for m in pattern.finditer(doc.text)]
    return [Match(slot, spec["part"], doc.name, doc.file, f"p{n}", m.group(0), _named(m), n)
            for n, text in enumerate(doc.page_texts, start=1)
            for m in pattern.finditer(squash(text))]


def _match_html_lines(slot, spec, doc):
    """One Match per text line the pattern matches; ref is 'line <n>' (0-based index into
    HtmlDocument.lines), so an extractor can order parts against the table markers."""
    pattern = re.compile(spec["pattern"])
    return [Match(slot, spec["part"], doc.name, doc.file, f"line {i}", line, _named(m))
            for i, line in enumerate(doc.lines)
            if not line.startswith(TABLE_MARK) and (m := pattern.search(line))]


MATCHERS = {
    ("html_lines", "html"): _match_html_lines,
    ("html_table", "html"): _match_html_table,
    ("pdf_table", "pdf"): _match_pdf_table,
    ("text", "html"): _match_text,
    ("text", "pdf"): _match_text,
}


@dataclass
class SlotMatch:
    slot: str
    parts: dict             # part name -> [Match]
    notes: list             # moved parts, extra copies elsewhere, missing optional parts

    def one(self, part):
        """The single match of a part, or raise."""
        found = self.parts.get(part) or []
        if len(found) != 1:
            raise SignatureError(f"{self.slot}: part {part} matched {len(found)} times, expected 1")
        return found[0]


def first_page_text(doc):
    """Whitespace-collapsed text of a document's first page (an HTML page's whole text)."""
    if doc.kind == "pdf":
        return squash(doc.page_texts[0]) if doc.page_texts else ""
    return doc.text


def resolve_role(catalogue, role, documents):
    """The source_name of the one document whose first page matches the role's
    `first_page` regex (slots.yaml `documents:`), or raise SignatureError."""
    spec = (catalogue.documents or {})[role]
    rx = re.compile(spec["first_page"])
    hits = sorted(n for n, d in documents.items() if rx.search(first_page_text(d)))
    if len(hits) != 1:
        raise SignatureError(f"document {role}: {len(hits)} documents have a first page "
                             f"matching {spec['first_page']!r}: {hits}")
    return hits[0]


def match_slot(catalogue, name, documents, parts_filter=None):
    """Find every signature part of slot `name` in `documents` ({source_name: document}).

    A part is looked for in every document. Matches in the document the part names win, and
    copies elsewhere are noted. If the named document has none, matches from exactly one
    other document are used and the move is noted. Within the chosen document each distinct
    set of named groups (e.g. one per project) must match once. A primary part with no
    match, or any part matched twice, raises SignatureError naming the slot and part.

    A part whose document is a role in slots.yaml `documents:` (e.g. admin_annex) is looked
    for only in the one document the role resolves to, found by its first-page title. A
    part with `after_part` may match more than once; its extractor picks the one that
    follows that part. `parts_filter`, if given, limits matching to those part names (a
    release run reads the annex parts, the policy build the announcement parts).
    """
    slot = catalogue.slots[name]
    parts, notes = {}, []
    for spec in slot.get("signature") or []:
        part = spec["part"]
        if parts_filter is not None and part not in parts_filter:
            continue
        if spec["document"] in (catalogue.documents or {}):
            doc_name = resolve_role(catalogue, spec["document"], documents)
            matcher = MATCHERS.get((spec["kind"], documents[doc_name].kind))
            chosen = matcher(name, spec, documents[doc_name]) if matcher else []
            notes.append(f"{name}.{part}: {spec['document']} is {documents[doc_name].file} "
                         f"(found by its first-page title)")
            if not chosen and spec["role"] == "primary":
                raise SignatureError(f"{name}: primary part {part} not found in "
                                     f"{documents[doc_name].file} ({spec['document']})")
            parts[part] = _check_dupes(name, part, spec, chosen)
            continue
        found = {}
        for doc in documents.values():
            matcher = MATCHERS.get((spec["kind"], doc.kind))
            if matcher is None:
                if spec["kind"] not in {k for k, _ in MATCHERS}:
                    raise SignatureError(f"{name}: part {part}: kind {spec['kind']} not supported yet")
                continue
            hits = matcher(name, spec, doc)
            if hits:
                found[doc.name] = hits
        if spec["document"] in found:
            chosen = found.pop(spec["document"])
            notes += [f"{name}.{part}: also matched in {d} ({len(h)}x), not used"
                      for d, h in found.items()]
        elif len(found) == 1:
            (doc_name, chosen), = found.items()
            notes.append(f"{name}.{part}: expected in {spec['document']}, found in {doc_name}")
        elif found:
            raise SignatureError(f"{name}: part {part} not in {spec['document']}, and found in "
                                 f"several other documents: {sorted(found)}")
        else:
            chosen = []
        if not chosen:
            if spec["role"] == "primary":
                raise SignatureError(f"{name}: primary part {part} not found in any document")
            notes.append(f"{name}.{part}: not found ({spec['role']})")
        parts[part] = _check_dupes(name, part, spec, chosen)
    return SlotMatch(name, parts, notes)


def _check_dupes(name, part, spec, chosen):
    if spec.get("after_part"):
        return chosen
    keys = [m.groups for m in chosen]
    dupes = sorted({dict(k).get("project", str(k)) for k in keys if keys.count(k) > 1})
    if dupes:
        raise SignatureError(f"{name}: part {part} matched more than once in "
                             f"{chosen[0].file}: {dupes}")
    return chosen
