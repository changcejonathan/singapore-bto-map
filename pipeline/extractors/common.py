"""Helpers shared by the launch extractors.

Every extractor returns an Extract: the slot's records (schema fields plus provenance) and
log entries for facts that are seen but not stored (extra price sets, stripped markers,
cross-checks). Any value that can't be read exactly raises ExtractionError: nothing is
guessed or filled in.
"""
import re
from dataclasses import dataclass, field

from pipeline.documents import squash

PROVENANCE = ["source_file", "source_ref", "extractor_version"]
LOG_COLUMNS = ["slot", "part", "project_name", "item", "value", "source_file", "source_ref"]

# Markers HDB attaches to names and labels; each points at a footnote.
MARKERS = re.compile(r"\s*(\^\^|##|[~^#*@])\s*")
PRICE_RANGE = re.compile(r"\$([\d,]+)\s*-\s*\$([\d,]+)")
TABLE_LABEL = re.compile(r"Table [A-Z]\(\d+\)\(\w+\)")


class ExtractionError(Exception):
    pass


@dataclass
class Extract:
    slot: str
    version: str
    columns: list
    rows: list = field(default_factory=list)
    log: list = field(default_factory=list)

    def add(self, row, source_file, source_ref):
        self.rows.append({**row, "source_file": source_file, "source_ref": source_ref,
                          "extractor_version": self.version})

    def passed(self, part, project_name, item, detail, source_file, source_ref):
        """Log a check the extractor made and passed (it raises on a failure)."""
        self.note(part, project_name, f"check: {item}", detail, source_file, source_ref)

    def note(self, part, project_name, item, value, source_file, source_ref):
        self.log.append({"slot": self.slot, "part": part, "project_name": project_name,
                         "item": item, "value": value, "source_file": source_file,
                         "source_ref": source_ref})


def strip_markers(text):
    """('Sembawang Portico', '~') for 'Sembawang\\nPortico ~'. Markers are kept verbatim,
    in order, space-separated."""
    markers = [m.strip() for m in MARKERS.findall(text or "")]
    return squash(MARKERS.sub(" ", text or "")), " ".join(markers)


def money(text):
    return int(text.replace(",", ""))


def price_range(cell):
    """(min, max) from '$142,000 - $184,000', or raise."""
    m = PRICE_RANGE.fullmatch(squash(cell))
    if not m:
        raise ExtractionError(f"unparseable price range: {cell!r}")
    return money(m.group(1)), money(m.group(2))


def int_cell(cell, what):
    text = squash(cell)
    if not re.fullmatch(r"\d+", text):
        raise ExtractionError(f"{what}: not a whole number: {cell!r}")
    return int(text)


def area_range(cell, what):
    """(verbatim, min, max) for '48' or '38 - 40'."""
    text = squash(cell)
    m = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", text)
    if not m:
        raise ExtractionError(f"{what}: unparseable floor area {cell!r}")
    lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
    if lo > hi:
        raise ExtractionError(f"{what}: floor area {cell!r} runs backwards")
    return text, lo, hi


def table_label(doc, match):
    """'Table A(1)(a)' printed just before a PDF title match, or ''."""
    text = squash(doc.page_texts[match.page - 1])
    at = text.find(match.text)
    labels = TABLE_LABEL.findall(text[:at] if at >= 0 else "")
    return labels[-1] if labels else ""


def pdf_ref(page, label):
    return f"p{page} {label}".strip()


def part_spec(slot_spec, part):
    for spec in slot_spec.get("signature") or []:
        if spec["part"] == part:
            return spec
    raise KeyError(part)


def column_index(header_cells, names):
    """{name: column index} for each column name, found by header text.

    header_cells[i] is the normalised header text of column i. A name matches a column
    whose header contains it (case-insensitive). Where a longer name also contains it
    ('Internal Floor Area' contains 'Floor Area'), columns matching the longer name are
    left to it. Each name must end with exactly one column.
    """
    low = [h.lower() for h in header_cells]
    out = {}
    for name in names:
        n = name.lower()
        hits = {i for i, h in enumerate(low) if n in h}
        for other in names:
            o = other.lower()
            if o != n and n in o:
                hits -= {i for i, h in enumerate(low) if o in h}
        if len(hits) != 1:
            raise ExtractionError(f"column {name!r}: {len(hits)} matching columns in header "
                                  f"{header_cells}")
        out[name] = hits.pop()
    return out


def header_cells(rows):
    """Per-column header text across several header rows."""
    width = max(len(r) for r in rows)
    return [squash(" ".join((r[i] or "") for r in rows if i < len(r))) for i in range(width)]


def check_price_count(doc, page_no, table, rows, what, out, slot_part):
    """Row-count check independent of pdfplumber's cell assignment: the price ranges in
    the page text inside the table's box must number the same as those in its cells."""
    in_text = len(PRICE_RANGE.findall(squash(doc.page(page_no).crop(table.bbox).extract_text())))
    in_cells = sum(len(PRICE_RANGE.findall(squash(c))) for r in rows for c in r if c)
    if in_text != in_cells:
        raise ExtractionError(f"{doc.file} p{page_no} {what}: {in_text} price ranges in the page "
                              f"text, {in_cells} in the table cells")
    out.passed(slot_part, "", f"price ranges in {what} text = cells", str(in_cells),
               doc.file, f"p{page_no}")


def pdf_table_at(doc, page, bbox):
    """The pdfplumber Table on `page` whose bbox is `bbox`."""
    for t in doc.page(page).find_tables():
        if tuple(t.bbox) == tuple(bbox):
            return t
    raise ExtractionError(f"{doc.file} p{page}: table {bbox} not found again")


def geometric_headers(page, table, first):
    """Per-column header text for a PDF table, found by position.

    pdfplumber can split a header into different cells from the data under it (the 2026-11
    supply table: 'Waiting Time' heads cell 2 while the waits sit in cell 1). So each header
    word (between the table top and row `first`, the first data row) is given to the data
    column whose x-range contains its centre. Data columns are those with text in a data row
    of at least two filled cells (section rows span the table and are left out). Returns a
    list as long as the table is wide, '' for columns that hold no data.
    """
    rows = table.extract()
    width = len(table.rows[0].cells)
    ranges = {}
    for geom, r in zip(table.rows[first:], rows[first:]):
        if sum(1 for c in r if c) < 2:
            continue
        for i, (cell, text) in enumerate(zip(geom.cells, r)):
            if cell and text:
                lo, hi = ranges.get(i, (cell[0], cell[2]))
                ranges[i] = (min(lo, cell[0]), max(hi, cell[2]))
    top, bottom = table.bbox[1] - 1, table.rows[first].bbox[1] + 1
    words = [w for w in page.extract_words()
             if w["top"] >= top and w["bottom"] <= bottom
             and w["x0"] >= table.bbox[0] - 1 and w["x1"] <= table.bbox[2] + 1]
    columns = [[] for _ in range(width)]
    for w in words:
        x = (w["x0"] + w["x1"]) / 2
        hits = [i for i, (lo, hi) in ranges.items() if lo <= x <= hi]
        if len(hits) != 1:
            raise ExtractionError(f"p{page.page_number}: header word {w['text']!r} at x={x:.0f} "
                                  f"is under {len(hits)} data columns")
        columns[hits[0]].append(w)
    return [squash(" ".join(w["text"] for w in _reading_order(ws))) for ws in columns]


def _reading_order(words, gap=4):
    """Words in lines (a word within `gap` points of the line's first word joins it, so a
    raised '#' stays on its line), each line left to right."""
    lines = []
    for w in sorted(words, key=lambda w: w["top"]):
        if lines and w["top"] - lines[-1][0]["top"] <= gap:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [w for line in lines for w in sorted(line, key=lambda w: w["x0"])]


def column_edges(table):
    """x of every cell edge in any row, for comparing two tables' columns (a merged header
    cell in one row hides an edge that the data rows show)."""
    return sorted({round(x) for r in table.rows for c in r.cells if c for x in (c[0], c[2])})
