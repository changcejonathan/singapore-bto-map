"""supply_pricing: Annex A's supply table (one row per project x flat type x printed
variant x floor area), plus the parts around it:

- the White-flat note (labels): sets white_option and the printed reduction;
- the floor-finish price set (logged only): checked to cover exactly the marked projects'
  flat types;
- the 2-room Flexi lease table (logged only): every project block must list the leases in
  order, a block may not start without its own name, and the 99-year rows must equal the
  project's supply-table 2-room Flexi ranges (as a set: no Type is assigned);
- the CCA lease table (logged only): its presence is logged; it is not parsed.

Ported from poc_pipeline/extract_launch.py (annex_a_supply, annex_a_flexi_99yr). Columns
are found by header text, never by position, and the project carry-down resets at each
section row.
"""
import re
from collections import Counter

from pipeline.documents import squash
from pipeline.extractors.common import (
    TABLE_LABEL,
    Extract,
    ExtractionError,
    area_range,
    check_price_count,
    column_edges,
    column_index,
    geometric_headers,
    header_cells,
    int_cell,
    money,
    part_spec,
    pdf_ref,
    pdf_table_at,
    price_range,
    strip_markers,
    table_label,
)

VERSION = "1"
COLUMNS = ["release", "project_name", "flat_type", "flat_type_printed", "flat_variant",
           "lease_years", "units", "floor_area_sqm", "floor_area_min_sqm", "floor_area_max_sqm",
           "internal_floor_area_sqm", "internal_floor_area_min_sqm",
           "internal_floor_area_max_sqm", "price_min", "price_max", "est_wait_months",
           "white_option", "white_price_reduction_sgd"]

# Printed flat-type label -> flat_type. A label may add one bracket: a lease
# ('(40-yr Lease)') or a variant in HDB's words ('(with balcony)').
BASE_LABELS = {"2-room Flexi": "2-room Flexi", "3-room": "3-room", "4-room": "4-room",
               "5-room": "5-room", "3Gen": "3Gen", "CCA": "Community Care Apartment"}
LABEL = re.compile(r"(?P<base>2-room Flexi|3-room|4-room|5-room|3Gen|CCA)"
                   r"(?: \((?P<paren>[^)]*)\))?")
LEASE_IN_LABEL = re.compile(r"(\d+)-yr Lease")
DEFAULT_LEASE = re.compile(r"Unless otherwise stated, the indicative price range of the flats "
                           r"(?:are|is) based on (\d+)-year leases")
# '5) ~ Prices ...': a note number is followed by its marker or a capital, which keeps
# '2-room Flexi (Type 1) flats' from reading as note 1.
NOTE_END_HEADING = re.compile(r"[A-Z]{2,}(?: [A-Z]{2,}){2,}")
NOTE_START = re.compile(r"(?:^|\s)(\d+)\)\s(?=\^\^|##|[~^#*@]|[A-Z])")


def parse_label(cell, variants, default_lease):
    """(flat_type, printed label, variant, lease_years, markers) for a flat-type cell."""
    printed, markers = strip_markers(cell)
    m = LABEL.fullmatch(printed)
    if not m:
        raise ExtractionError(f"unknown flat type label {cell!r}")
    variant, lease = "", default_lease
    paren = m.group("paren")
    if paren:
        lm = LEASE_IN_LABEL.fullmatch(paren)
        if lm:
            lease = int(lm.group(1))
        elif paren in variants:
            variant = paren
        else:
            raise ExtractionError(f"label {cell!r}: bracket {paren!r} is neither a lease nor a "
                                  f"variant in slots.yaml ({variants})")
    return BASE_LABELS[m.group("base")], printed, variant, lease, markers


def annex_text(doc):
    return squash(" ".join(doc.page_texts))


def _without_page_number(text):
    lines = (text or "").rstrip().split("\n")
    return "\n".join(lines[:-1] if lines and lines[-1].strip().isdigit() else lines)


def numbered_note(doc, match):
    """The whole numbered note ('5) ~ Prices include ...') holding a text match, across
    pages, with page numbers dropped. It ends at the next numbered note, the next table
    label or an upper-case heading. Returns (number, marker, text)."""
    pages = [squash(_without_page_number(t)) for t in doc.page_texts]
    text = " ".join(pages[match.page - 1:])
    at = text.find(match.text)
    starts = [m for m in NOTE_START.finditer(text) if m.start() < at]
    if not starts:
        raise ExtractionError(f"{doc.file} {match.ref}: no numbered note around {match.text!r}")
    start = starts[-1]
    ends = [m.start() for m in (NOTE_START.search(text, at), TABLE_LABEL.search(text, at),
                                NOTE_END_HEADING.search(text, at)) if m]
    body = text[start.end(): min(ends, default=len(text))]
    mk = re.match(r"(\^\^|##|[~^#*@])\s", body)
    if not mk:
        raise ExtractionError(f"{doc.file} {match.ref}: note {start.group(1)} has no marker")
    return start.group(1), mk.group(1), body[mk.end():].strip()


# ---------------------------------------------------------------- supply table

def supply_rows(release, slot_spec, sm, doc, out):
    spec = part_spec(slot_spec, "supply_table")
    m = sm.one("supply_table")
    table = pdf_table_at(doc, m.table_page, m.table_bbox)
    rows = table.extract()
    label = re.compile(spec["row_labels"])
    first = next((i for i, r in enumerate(rows) if r[0] and label.fullmatch(squash(r[0]))), None)
    if first is None or first == 0:
        raise ExtractionError(f"{doc.file} p{m.table_page}: no section row after the header")
    if first > spec.get("header_rows_max", 1):
        raise ExtractionError(f"{doc.file} p{m.table_page}: header has {first} rows, more than "
                              f"header_rows_max {spec.get('header_rows_max')}")
    # By position: in 2026-11 the header cells don't line up with the data cells.
    cols = column_index(geometric_headers(doc.page(m.table_page), table, first), spec["columns"])
    _check_no_continuation(doc, m, spec)
    check_price_count(doc, m.table_page, table, rows, "supply table", out, "supply_table")

    lease_m = DEFAULT_LEASE.search(annex_text(doc))
    if not lease_m:
        raise ExtractionError(f"{doc.file}: no 'Unless otherwise stated ... N-year leases' note")
    default_lease = int(lease_m.group(1))
    variants = slot_spec["schema"]["flat_variant"]["allowed"]
    ref = pdf_ref(m.table_page, table_label(doc, m))
    out.note("supply_table", "", "default lease", lease_m.group(0), doc.file, "annex note")

    section, project, wait, markers = None, None, None, {}
    for r in rows[first:]:
        cell = lambda name: r[cols[name]]
        lead = squash(r[0] or "")
        others = [cell(n) for n in spec["columns"] if cols[n] != 0]
        if lead and label.fullmatch(lead) and not any(others):
            section, project, wait = label.fullmatch(lead).group(1), None, None
            continue
        if section is None:
            raise ExtractionError(f"{doc.file} {ref}: row before any section: {r}")
        if cell("Project"):
            project, mk = strip_markers(cell("Project"))
            markers[project] = mk
            if not cell("Waiting Time"):
                raise ExtractionError(f"{doc.file} {ref}: {project} has no waiting time")
            wait = squash(cell("Waiting Time"))
            out.note("supply_table", project, "section", section, doc.file, ref)
            if mk:
                out.note("supply_table", project, "name_markers", mk, doc.file, ref)
        elif cell("Waiting Time"):
            raise ExtractionError(f"{doc.file} {ref}: waiting time without a project: {r}")
        if project is None:
            raise ExtractionError(f"{doc.file} {ref}: row without a project in its section: {r}")
        what = f"{doc.file} {ref} {project}"
        flat_type, printed, variant, lease, label_markers = parse_label(
            cell("Flat Type"), variants, default_lease)
        if label_markers:
            out.note("supply_table", project, f"label markers {printed}", label_markers,
                     doc.file, ref)
        area, a_lo, a_hi = area_range(cell("Floor Area"), what)
        inner, i_lo, i_hi = area_range(cell("Internal Floor Area"), what)
        p_lo, p_hi = price_range(cell("Indicative Price Range"))
        out.add({"release": release, "project_name": project, "flat_type": flat_type,
                 "flat_type_printed": printed, "flat_variant": variant, "lease_years": lease,
                 "units": int_cell(cell("No. of Units"), what),
                 "floor_area_sqm": area, "floor_area_min_sqm": a_lo, "floor_area_max_sqm": a_hi,
                 "internal_floor_area_sqm": inner, "internal_floor_area_min_sqm": i_lo,
                 "internal_floor_area_max_sqm": i_hi, "price_min": p_lo, "price_max": p_hi,
                 "est_wait_months": wait, "white_option": "false",
                 "white_price_reduction_sgd": ""}, doc.file, ref)
    return markers


def _check_no_continuation(doc, m, spec):
    """The supply table has always fitted on one page. If the next page starts with a
    table carrying the same header, stop: continuation rows would need a label carried
    across the break, which is the PoC's page-break hazard."""
    if m.table_page >= len(doc.page_texts):
        return
    for t in doc.page(m.table_page + 1).find_tables():
        rows = t.extract()
        if len(rows[0]) > 1:
            text = squash(" ".join(c or "" for r in rows[:spec.get("header_rows_max", 1)] for c in r))
            if all(c.lower() in text.lower() for c in spec["columns"]):
                raise ExtractionError(f"{doc.file}: supply table continues onto "
                                      f"p{m.table_page + 1}; not handled")


# ---------------------------------------------------------------- notes

def white_flats(sm, doc, markers, out):
    """Apply the White-flat note to the rows of the projects carrying its marker."""
    hits = sm.parts.get("white_flat_note") or []
    if len(hits) > 1:
        raise ExtractionError(f"{doc.file}: White-flat note printed {len(hits)} times")
    if not hits:
        return
    number, marker, text = numbered_note(doc, hits[0])
    ref = f"{hits[0].ref} note {number}"
    reductions = {f"{t}": money(a) for a, t in
                  re.findall(r"\$([\d,]+) for (\S+) flats", text)}
    if not reductions:
        raise ExtractionError(f"{doc.file} {hits[0].ref}: no reductions in {text!r}")
    projects = [p for p, mk in markers.items() if marker in mk.split()]
    if not projects:
        raise ExtractionError(f"{doc.file}: White-flat note {marker!r} matches no project")
    for p in projects:
        out.note("white_flat_note", p, "note", text, doc.file, ref)
    named = set()
    for row in out.rows:
        if row["project_name"] in projects and row["flat_type"] in reductions:
            row["white_option"] = "true"
            row["white_price_reduction_sgd"] = reductions[row["flat_type"]]
            row["source_ref"] += f"; {ref}"
            named.add((row["project_name"], row["flat_type"]))
    for p in projects:
        missing = [t for t in reductions if (p, t) not in named]
        if missing:
            raise ExtractionError(f"White-flat note names {missing} but {p} has no such rows")


def floor_finish(sm, doc, markers, out):
    """Log the second price set (without floor finishes) and check it covers exactly the
    marked projects' flat types."""
    hits = sm.parts.get("floor_finish_prices") or []
    if len(hits) > 1:
        raise ExtractionError(f"{doc.file}: floor-finish note printed {len(hits)} times")
    marked = sorted(p for p, mk in markers.items() if "~" in mk.split())
    if not hits:
        if marked:
            raise ExtractionError(f"{marked} carry '~' but no floor-finish note was found")
        return
    hit = hits[0]
    number, marker, text = numbered_note(doc, hit)
    ref = f"{hit.ref} note {number}"
    after = text.split("as follows:", 1)
    if len(after) != 2:
        # Logged-only part in a new format (2026-11: one paragraph for one project): logged
        # as present, not parsed, instead of new parsing code (user, 2026-11-06). The marked
        # projects must still be the ones the note names.
        unnamed = [p for p in marked if p not in text]
        if marker != "~" or unnamed:
            raise ExtractionError(f"floor-finish note ({marker}) doesn't name {unnamed}")
        for p in marked:
            out.note("floor_finish_prices", p, "present, not parsed", text, doc.file, ref)
        return
    items = re.split(r"\s*\([a-z]\)\s*", after[1])
    found = {}
    for item in filter(None, items):
        name, _, prices = item.partition(" - ")
        name = squash(name)
        entries = re.findall(r"\$([\d,]+) to \$([\d,]+) for (.+?) flats", re.sub(r"-\s+", "-", prices))
        if not entries:
            raise ExtractionError(f"{doc.file} {hit.ref}: unreadable item {item!r}")
        found[name] = entries
    if marker != "~" or sorted(found) != marked:
        raise ExtractionError(f"floor-finish note ({marker}) lists {sorted(found)}, "
                              f"projects marked '~' are {marked}")
    for name, entries in found.items():
        types = Counter()
        for lo, hi, printed in entries:
            types[parse_label(re.sub(r" \(Type \d\)", "", printed), [], 0)[0]] += 1
            out.note("floor_finish_prices", name, f"without floor finishes: {printed}",
                     f"{money(lo)}-{money(hi)}", doc.file, ref)
        supply = Counter(r["flat_type"] for r in out.rows if r["project_name"] == name)
        if types != supply:
            raise ExtractionError(f"floor-finish prices for {name} cover {dict(types)}, "
                                  f"supply rows are {dict(supply)}")
        out.passed("floor_finish_prices", name, "second price set covers the supply rows",
                   str(dict(types)), doc.file, ref)


# ---------------------------------------------------------------- 2-room Flexi lease table

def flexi_lease_table(slot_spec, sm, doc, out):
    """Read every block of the lease table, log it, and check it (see module doc)."""
    spec = part_spec(slot_spec, "flexi_lease_table")
    hits = sm.parts.get("flexi_lease_table") or []
    flexi_projects = list(dict.fromkeys(r["project_name"] for r in out.rows
                                        if r["flat_type"] == "2-room Flexi"))
    if not hits:
        if flexi_projects:
            raise ExtractionError("2-room Flexi lease table not found")
        return
    m = hits[0]
    label = re.compile(part_spec(slot_spec, "supply_table")["row_labels"])
    expected = [str(x) for x in spec["leases"]]
    blocks, order, project, cols, edges = {}, [], None, None, None
    for page_no, table in _lease_table_pages(doc, m):
        rows = table.extract()
        first = next(i for i, r in enumerate(rows)
                     if any(c and re.fullmatch(r"\d+", squash(c)) for c in r)
                     or (r[0] and label.fullmatch(squash(r[0]))))
        ref = pdf_ref(page_no, table_label(doc, m))
        header = header_cells(rows[:first]) if first else []
        if first and all(c.lower() in " ".join(header).lower() for c in spec["columns"]):
            cols, edges = column_index(header, spec["columns"]), column_edges(table)
        elif cols is None or first:
            break                       # not the lease table: it has ended
        else:
            # No header repeated on this page (2026-11 p7). A continuation only if its
            # columns line up with the table before and a block is still open (user,
            # 2026-11-06); the lease-sequence check below still covers every block.
            if not _same_columns(column_edges(table), edges):
                break
            if project is None or blocks[project][-1][0] == expected[-1]:
                raise ExtractionError(f"{doc.file} {ref}: headerless table at the top of the page "
                                      f"but no block is open")
            out.passed("flexi_lease_table", project, "headerless page-break continuation",
                       f"columns line up; block open at lease {blocks[project][-1][0]}",
                       doc.file, ref)
        x0, _, x1, _ = table.rows[0].cells[cols["Project"]] if first else _column_box(table, edges, cols)
        check_price_count(doc, page_no, table, rows, "lease table", out, "flexi_lease_table")
        for geom, r in list(zip(table.rows, rows))[first:]:
            lead = squash(r[cols["Project"]] or "")
            if lead and label.fullmatch(lead) and not r[cols["Lease"]]:
                continue
            lease = squash(r[cols["Lease"]])
            name = lead
            if lease == expected[0] and not name:
                # The merged name cell of a block starting at the foot of a page comes back
                # empty (Woodgrove Acres, 2026-06 p5): read the first-column strip instead.
                name = strip_text(doc.page(page_no), (x0, geom.bbox[1], x1, geom.bbox[3]))
                if name:
                    if strip_markers(name)[0] not in flexi_projects:
                        raise ExtractionError(f"{doc.file} {ref}: strip name {name!r} isn't a "
                                              f"2-room Flexi project in the supply table")
                    out.note("flexi_lease_table", strip_markers(name)[0],
                             "name read from first-column strip", f"lease {lease} row",
                             doc.file, ref)
            if name:
                if lease != expected[0]:
                    raise ExtractionError(f"{doc.file} {ref}: block {name!r} starts at lease {lease}")
                project = strip_markers(name)[0]
                if project in blocks:
                    raise ExtractionError(f"{doc.file} {ref}: {project} has two blocks")
                blocks[project] = []
                order.append(project)
            elif lease == expected[0] or project is None:
                raise ExtractionError(f"{doc.file} {ref}: block at lease {lease} has no project "
                                      f"name (a label would be carried across)")
            t1, t2 = price_range(r[cols["2R Flexi (Type 1)"]]), price_range(r[cols["2R Flexi (Type 2)"]])
            blocks[project].append((lease, t1, t2, ref))
            for header, rng in (("2R Flexi (Type 1)", t1), ("2R Flexi (Type 2)", t2)):
                out.note("flexi_lease_table", project, f"lease {lease} {header}",
                         f"{rng[0]}-{rng[1]}", doc.file, ref)

    if order != flexi_projects:
        raise ExtractionError(f"lease table blocks {order}, supply 2-room Flexi projects "
                              f"{flexi_projects}")
    for project, rows in blocks.items():
        leases = [r[0] for r in rows]
        if leases != expected:
            raise ExtractionError(f"lease table {project}: leases {leases}, expected {expected}")
        _, t1, t2, ref = rows[-1]
        supply = sorted((r["price_min"], r["price_max"]) for r in out.rows
                        if r["project_name"] == project and r["flat_type"] == "2-room Flexi")
        if sorted([t1, t2]) != supply:
            raise ExtractionError(f"lease table {project} {expected[-1]}-year rows {sorted([t1, t2])} "
                                  f"!= supply 2-room Flexi ranges {supply}")
        out.passed("flexi_lease_table", project, "leases in order", " ".join(leases), doc.file, ref)
        out.passed("flexi_lease_table", project, f"{expected[-1]}-year rows = supply 2-room Flexi rows",
                   str(supply), doc.file, ref)


def strip_text(page, box):
    """Text in one cell-sized strip of the page."""
    return squash(page.crop(box).extract_text())


def _lease_table_pages(doc, m):
    """(page, table): the table below the title, then the top table of each following page.
    The caller decides where the lease table ends."""
    yield m.table_page, pdf_table_at(doc, m.table_page, m.table_bbox)
    for page_no in range(m.table_page + 1, len(doc.page_texts) + 1):
        tables = [t for t in doc.page(page_no).find_tables() if len(t.rows[0].cells) > 1]
        if not tables:
            return
        yield page_no, min(tables, key=lambda t: t.bbox[1])


def _same_columns(a, b, tolerance=2):
    return len(a) == len(b) and all(abs(x - y) <= tolerance for x, y in zip(a, b))


def _column_box(table, edges, cols):
    """x-range of the Project column in a headerless continuation table."""
    cell = table.rows[0].cells[cols["Project"]]
    if cell:
        return cell
    i = cols["Project"]
    return (edges[i], table.bbox[1], edges[i + 1], table.bbox[3])


def cca_lease_table(sm, doc, out):
    """Logged-only and not parsed (user, 2026-11-06): its presence is recorded, nothing else.
    Rule for every logged-only table: one that breaks on a format change is downgraded to
    'present, not parsed' instead of gaining new parsing code (docs/LEARNINGS.md)."""
    for m in sm.parts.get("cca_lease_table") or []:
        out.note("cca_lease_table", "", "present, not parsed", m.text, doc.file,
                 pdf_ref(m.page, table_label(doc, m)))


# ---------------------------------------------------------------- entry point

def extract(release, slot_spec, sm, documents):
    out = Extract("supply_pricing", VERSION, COLUMNS)
    doc = documents[sm.one("supply_table").source_name]
    markers = supply_rows(release, slot_spec, sm, doc, out)
    white_flats(sm, doc, markers, out)
    floor_finish(sm, doc, markers, out)
    flexi_lease_table(slot_spec, sm, doc, out)
    cca_lease_table(sm, doc, out)
    return out
