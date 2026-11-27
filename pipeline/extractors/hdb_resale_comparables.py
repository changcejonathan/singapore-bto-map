"""hdb_resale_comparables: Annex A's per-project tables "Prices of <Project> ... and Resale
Comparables Nearby", one record per project x flat type that HDB compares.

The pages holding the tables are read as one stream of events in reading order: titles,
tables and '#' notes. Each title opens a project; the next table must name it in its
header; its '#' note closes it. A headerless table is a continuation across a page break
(Woodgrove Acres, 2026-06 p3 -> p4) and is accepted only when it is the first thing on its
page and the open project's note hasn't appeared yet, so the rows are placed by where HDB
printed them, not by carrying the last label forward.

'-' in the resale column means no comparables; the note must say so for that flat type.
Ported from poc_pipeline/resale_levels.py hdb_comparables().
"""
import re

from pipeline.documents import squash
from pipeline.extractors.common import (
    Extract,
    ExtractionError,
    check_price_count,
    column_edges,
    column_index,
    geometric_headers,
    money,
    pdf_ref,
    strip_markers,
    table_label,
)

VERSION = "1"
COLUMNS = ["release", "project_name", "flat_type", "no_comparables", "resale_price_min",
           "resale_price_max", "resale_floor_area_sqm", "comparable_lease_note",
           "comparable_remaining_lease_years"]
TABLE_COLUMNS = ["Flat Type", "Estimated Floor Area", "Transacted Prices"]
RESALE = re.compile(r"\$([\d,]+)\s*-\s*\$([\d,]+)\s*\((.+)\)")
# The '#' note starts a line; the header's "Resale Flats#" must not start one.
# Any whitespace between the closing words: 2026-02 breaks the line inside "making a\ncomparison".
NOTE = re.compile(r"^#\s*(.+?making\s+a\s+comparison\.)", re.S | re.M)
NO_COMPARABLE = re.compile(r"There are no comparable (.+?) resale flats nearby")
LEASES = re.compile(r"remaining leases? for (.+?) resale comparables (?:is|are) about (\d+) years")
# How a flat type is named in the notes, which speak of the resale flats ('2-room').
NOTE_NAME = {"2-room Flexi": "2-room", "3-room": "3-room", "4-room": "4-room",
             "5-room": "5-room", "3Gen": "3Gen"}


def _names(listing):
    """'2-room, 3-room and 4-room' -> {'2-room', '3-room', '4-room'}."""
    return {squash(x) for x in re.split(r",|\band\b", listing) if squash(x)}


def first_data_row(rows):
    """Index of the first row with a flat-type label cell, or None: the rows above it are
    the header (none for a page-break continuation)."""
    return next((i for i, r in enumerate(rows)
                 if any(c and LABEL_START.match(squash(c)) for c in r)), None)


def _events(doc, matches):
    first = min(m.page for m in matches)
    last = min(max(m.table_page for m in matches) + 1, len(doc.page_texts))
    events = [(m.page, m.top, "title", m) for m in matches]
    for page_no in range(first, last + 1):
        page = doc.page(page_no)
        for t in page.find_tables():
            rows = t.extract()
            if len(rows[0]) < 3 or first_data_row(rows) is None:
                continue
            events.append((page_no, t.bbox[1], "table", t))
        for hit in page.search(NOTE, regex=True):
            events.append((page_no, hit["top"], "note", squash(NOTE.match(hit["text"]).group(1))))
    return sorted(events, key=lambda e: (e[0], e[1]))


LABEL_START = re.compile(r"(2-room|3-room|4-room|5-room|3Gen)\b")


def _same_columns(a, b, tolerance=2):
    return len(a) == len(b) and all(abs(x - y) <= tolerance for x, y in zip(a, b))


def extract(release, slot_spec, sm, documents):
    out = Extract("hdb_resale_comparables", VERSION, COLUMNS)
    matches = sm.parts["comparables_table"]
    doc = documents[matches[0].source_name]
    allowed = slot_spec["schema"]["flat_type"]["allowed"]
    by_top = {(m.table_page, m.table_bbox): m for m in matches}

    current, done = None, []   # current: the open project

    def close(note, page_no):
        if current is None or not current["rows"]:
            raise ExtractionError(f"{doc.file} p{page_no}: '#' note with no table before it")
        current["note"] = note
        done.append(current)

    page_first = {}
    for page_no, top, kind, obj in _events(doc, matches):
        is_first = page_first.setdefault(page_no, (kind, top)) == (kind, top)
        if kind == "title":
            if current is not None and "note" not in current:
                raise ExtractionError(f"{doc.file} p{page_no}: title {obj.text!r} before the "
                                      f"note of {current['project']}")
            current = {"project": obj.group("project"), "rows": [], "refs": [],
                       "label": table_label(doc, obj)}
            continue
        if kind == "table":
            rows = obj.extract()
            check_price_count(doc, page_no, obj, rows, "comparables table", out,
                              "comparables_table")
            first = first_data_row(rows)
            if first > 0:
                if current is None or current["rows"] or "note" in current:
                    raise ExtractionError(f"{doc.file} p{page_no}: comparables table without "
                                          f"its own title")
                if (page_no, tuple(obj.bbox)) not in by_top:
                    raise ExtractionError(f"{doc.file} p{page_no}: table isn't the one below "
                                          f"the title of {current['project']}")
                # By position: Toa Payoh Hillside's table (2026-11) has 9 cells a row and its
                # header cells sit beside the data cells.
                headers = geometric_headers(doc.page(page_no), obj, first)
                cols = column_index(headers, TABLE_COLUMNS)
                header_name = squash(headers[cols["Estimated Floor Area"]].split("(")[0])
                if header_name != current["project"]:
                    raise ExtractionError(f"{doc.file} p{page_no}: table header names "
                                          f"{header_name!r}, title names {current['project']!r}")
                current["cols"], current["edges"], body = cols, column_edges(obj), rows[first:]
            else:
                if current is None or not current["rows"] or "note" in current or not is_first:
                    raise ExtractionError(f"{doc.file} p{page_no}: headerless comparables table "
                                          f"that isn't a continuation of an open project")
                if not _same_columns(column_edges(obj), current["edges"]):
                    raise ExtractionError(f"{doc.file} p{page_no}: continuation's columns "
                                          f"{column_edges(obj)} don't line up with "
                                          f"{current['edges']}")
                out.passed("comparables_table", current["project"], "page-break continuation",
                           f"first on p{page_no}, before the project's '#' note", doc.file,
                           pdf_ref(page_no, current["label"]))
                body = rows
            current["refs"].append(pdf_ref(page_no, current["label"]))
            for r in body:
                current["rows"].append((r, page_no))
            continue
        close(obj, page_no)
    if current is not None and "note" not in current:
        raise ExtractionError(f"{doc.file}: no '#' note after the table of {current['project']}")
    if sorted(p["project"] for p in done) != sorted(dict(m.groups)["project"] for m in matches):
        raise ExtractionError("comparables tables and titles don't pair up")

    for p in done:
        _project_rows(release, p, allowed, doc, out)
    return out


def _project_rows(release, p, allowed, doc, out):
    cols, note = p["cols"], p["note"]
    none_named = {squash(x) for x in NO_COMPARABLE.findall(note)}
    lease_years = {}
    for listing, years in LEASES.findall(note):
        for name in _names(listing):
            lease_years[name] = int(years)
    seen = set()
    ref = p["refs"][0]
    for r, page_no in p["rows"]:
        ref = pdf_ref(page_no, p["label"])
        flat_type, markers = strip_markers(r[cols["Flat Type"]])
        if flat_type not in allowed:
            raise ExtractionError(f"{doc.file} {ref}: {p['project']}: unknown flat type {flat_type!r}")
        if flat_type in seen:
            raise ExtractionError(f"{doc.file} {ref}: {p['project']} {flat_type} printed twice")
        seen.add(flat_type)
        resale = squash(r[cols["Transacted Prices"]])
        name = NOTE_NAME[flat_type]
        row = {"release": release, "project_name": p["project"], "flat_type": flat_type,
               "comparable_lease_note": note, "resale_price_min": "", "resale_price_max": "",
               "resale_floor_area_sqm": "", "comparable_remaining_lease_years": ""}
        if resale == "-":
            if name not in none_named:
                raise ExtractionError(f"{doc.file} {ref}: {p['project']} {flat_type} is '-' but the "
                                      f"note doesn't say there are no comparable {name} flats")
            row["no_comparables"] = "true"
        else:
            m = RESALE.fullmatch(resale)
            if not m:
                raise ExtractionError(f"{doc.file} {ref}: {p['project']} {flat_type}: "
                                      f"unparseable resale cell {resale!r}")
            if name in none_named:
                raise ExtractionError(f"{doc.file} {ref}: {p['project']} {flat_type} has prices but "
                                      f"the note says there are none")
            row.update(no_comparables="false", resale_price_min=money(m.group(1)),
                       resale_price_max=money(m.group(2)), resale_floor_area_sqm=squash(m.group(3)))
            if name in lease_years:
                row["comparable_remaining_lease_years"] = lease_years[name]
            else:
                out.note("comparables_table", p["project"], f"{flat_type} remaining lease",
                         "note gives no 'about N years' for this flat type", doc.file, ref)
        if markers:
            out.note("comparables_table", p["project"], f"{flat_type} label markers", markers,
                     doc.file, ref)
        out.add(row, doc.file, ref)
    out.passed("comparables_table", p["project"], "'-' rows agree with the '#' note",
               ", ".join(sorted(none_named)) or "no '-' rows", doc.file, ref)
    unknown = none_named - {NOTE_NAME[t] for t in seen}
    if unknown:
        raise ExtractionError(f"{doc.file} {ref}: {p['project']} note names no comparables for "
                              f"{sorted(unknown)}, which the table doesn't list")
    extra = set(lease_years) - {NOTE_NAME[t] for t in seen}
    if extra:
        raise ExtractionError(f"{doc.file} {ref}: {p['project']} note gives leases for "
                              f"{sorted(extra)}, which the table doesn't list")
