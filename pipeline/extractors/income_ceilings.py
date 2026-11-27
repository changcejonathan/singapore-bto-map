"""income_ceilings: the BTO income-ceiling table in a release's administrative annex.

The annex is found by its first-page title (slots.yaml `documents: admin_annex`), never by
its letter, and the table by its title core ("Income Ceilings for <Mon YYYY> BTO
Exercise"), with the SBF table excluded. One record per project x flat category with a
printed ceiling; a blank cell means the project doesn't offer that category and is not a
record. Columns are found by header text.

- The table may run on to the next page with its header repeated (2026-11 p1 to p2). The
  topmost table of the next page is read as a continuation only if its header text is the
  same and nothing but a page number is printed above it.
- Each row label reads 'Name (Class)'. The name and class must both match the roster.
- The extended-family note used is the first one after the table ends, and it must come
  before the next table title (2026-02 prints it again under the SBF table).
- The count of '$' figures in the page text inside the table equals the count in the
  cells, so no cell is dropped or invented by the table parser.
"""
import re

from pipeline.catalogue import _ws_regex
from pipeline.documents import squash
from pipeline.extractors.common import (
    Extract,
    ExtractionError,
    column_index,
    header_cells,
    money,
    part_spec,
)

VERSION = "income_ceilings/1"
COLUMNS = ["release", "project_name", "category", "ceiling_sgd",
           "extended_family_ceiling_sgd", "family_nucleus_ceiling_sgd"]

# Column heading text -> category (the slot's allowed values). Reading aid, not policy.
CATEGORY_COLUMNS = [("CCA", "CCA"), ("Short", "2-room Flexi short lease"),
                    ("99-Year", "2-room Flexi 99-year lease"), ("3-room", "3-room"),
                    ("4-room", "4-room"), ("5-room", "5-room"), ("3Gen", "3Gen")]
LABEL = re.compile(r"(?P<name>.+?) \((?P<cls>Standard|Plus|Prime)\)")
FIGURE = re.compile(r"\$[\d,]+")
TABLE_TITLE = re.compile(r"Table\s+[A-Z](?:\(\d\))?\s*:")
TABLE_REF = re.compile(r"Table [A-Z](?:\(\d\))?")


def _tables(page):
    return [t for t in page.find_tables() if t.rows and len(t.rows[0].cells) > 1]


def _blank(row):
    return all(not squash(c) for c in row)


def _header_rows(rows, rows_max, where):
    """Number of header rows: those before the first 'Name (Class)' row."""
    for i, r in enumerate(rows):
        if r and LABEL.fullmatch(squash(r[0])):
            if not 1 <= i <= rows_max:
                raise ExtractionError(f"{where}: {i} header rows (at most {rows_max})")
            return i
    raise ExtractionError(f"{where}: no 'Name (Class)' row")


def _columns(header, where):
    names = ["Project"] + [h for h, _ in CATEGORY_COLUMNS
                           if h != "CCA" or any("CCA" in c for c in header)]
    try:
        index = column_index(header, names)
    except ExtractionError as e:
        raise ExtractionError(f"{where}: {e}") from None
    used = set(index.values())
    stray = [h for i, h in enumerate(header) if h and i not in used]
    if stray:
        raise ExtractionError(f"{where}: header columns not read: {stray}")
    return index


def _figure_count(doc, page_no, table):
    return len(FIGURE.findall(squash(doc.page(page_no).crop(table.bbox).extract_text())))


def _continuation(doc, page_no, header, n_header):
    """The topmost table of page `page_no` if it continues the table (same header, nothing
    above it but a page number), else None."""
    if page_no > len(doc.page_texts):
        return None
    page = doc.page(page_no)
    tables = _tables(page)
    if not tables:
        return None
    t = min(tables, key=lambda t: t.bbox[1])
    rows = t.extract()
    if len(rows) <= n_header or header_cells(rows[:n_header]) != header:
        return None
    above = squash(page.crop((0, 0, page.width, max(t.bbox[1] - 1, 1))).extract_text())
    if not re.fullmatch(r"\d*", above):
        return None
    return t


def _read_rows(rows, n_header, index, page_no, ref, roster, out, doc):
    records = []
    for r in rows[n_header:]:
        if _blank(r):
            continue
        label = squash(r[index["Project"]])
        m = LABEL.fullmatch(label)
        if not m:
            raise ExtractionError(f"{doc.file} p{page_no}: row label {label!r} is not "
                                  f"'Name (Class)'")
        name, cls = m.group("name"), m.group("cls")
        if roster is not None:
            if name not in roster:
                raise ExtractionError(f"{doc.file} p{page_no}: {name!r} is not in the roster")
            if roster[name] != cls:
                raise ExtractionError(f"{doc.file} p{page_no}: {name} printed as {cls}, roster "
                                      f"says {roster[name]}")
        for heading, category in CATEGORY_COLUMNS:
            if heading not in index:
                continue
            cell = squash(r[index[heading]])
            if not cell:
                continue
            if not re.fullmatch(r"\$[\d,]+", cell):
                raise ExtractionError(f"{doc.file} p{page_no} {name} {category}: unreadable "
                                      f"ceiling {cell!r}")
            records.append(({"project_name": name, "category": category,
                             "ceiling_sgd": money(cell[1:])}, f"p{page_no} {ref}"))
        out.passed("ceiling_table", name, "class in row label = roster", cls,
                   doc.file, f"p{page_no} {ref}")
    return records


def _note(doc, spec, start_page, start_bottom, out):
    """(extended, nucleus, ref) from the first note after (start_page, start_bottom), which
    must come before the next table title."""
    loose, pattern = re.compile(_ws_regex(spec["pattern"]), re.S), re.compile(spec["pattern"])
    for page_no in range(start_page, len(doc.page_texts) + 1):
        page = doc.page(page_no)
        floor = start_bottom if page_no == start_page else -1
        events = [(h["top"], "note", h) for h in page.search(loose, regex=True)
                  if h["top"] > floor]
        events += [(h["top"], "title", h) for h in page.search(TABLE_TITLE, regex=True)
                   if h["top"] > floor]
        for top, kind, hit in sorted(events, key=lambda e: e[0]):
            if kind == "title":
                raise ExtractionError(f"{doc.file} p{page_no}: next table title "
                                      f"{squash(hit['text'])!r} comes before the "
                                      f"extended-family note")
            m = pattern.search(squash(hit["text"]))
            out.passed("extended_family_note", "", "note follows the BTO table",
                       squash(hit["text"]), doc.file, f"p{page_no}")
            return money(m.group(1)), money(m.group(2)), f"p{page_no} note"
    raise ExtractionError(f"{doc.file}: no extended-family note after the BTO table")


def extract(release, slot_spec, match, docs, roster=None):
    """Extract for one release. `roster` is the project_roster rows (names and classes
    are checked against it); None skips that check (tests of the table alone)."""
    out = Extract("income_ceilings", VERSION, COLUMNS)
    spec = part_spec(slot_spec, "ceiling_table")
    m = match.one("ceiling_table")
    doc = docs[m.source_name]
    ref_m = TABLE_REF.match(m.text)
    ref = ref_m.group(0) if ref_m else "table"
    names = {r["project_name"]: r["classification"] for r in roster} if roster is not None else None

    page_no = m.table_page
    table = next((t for t in doc.page(page_no).find_tables()
                  if tuple(t.bbox) == tuple(m.table_bbox)), None)
    if table is None:
        raise ExtractionError(f"{doc.file} p{page_no}: table {m.table_bbox} not found again")
    rows = table.extract()
    where = f"{doc.file} p{page_no} {ref}"
    n_header = _header_rows(rows, spec.get("header_rows_max", 3), where)
    header = header_cells(rows[:n_header])
    index = _columns(header, where)
    out.note("ceiling_table", "", "table", f"{m.text} (header {header})", doc.file,
             f"p{m.page}")

    records, pieces = [], [(page_no, table, rows)]
    while True:
        nxt = _continuation(doc, pieces[-1][0] + 1, header, n_header)
        if nxt is None:
            break
        pieces.append((pieces[-1][0] + 1, nxt, nxt.extract()))
        out.note("ceiling_table", "", "continues on next page", "header repeated",
                 doc.file, f"p{pieces[-1][0]}")

    for p_no, t, t_rows in pieces:
        got = _read_rows(t_rows, n_header, index, p_no, ref, names, out, doc)
        in_text = _figure_count(doc, p_no, t)
        in_cells = sum(len(FIGURE.findall(squash(c))) for r in t_rows for c in r if c)
        if in_text != in_cells or in_cells != len(got):
            raise ExtractionError(f"{doc.file} p{p_no} {ref}: {in_text} '$' figures in the page "
                                  f"text, {in_cells} in the cells, {len(got)} read")
        out.passed("ceiling_table", "", "'$' figures in text = cells = records", str(in_cells),
                   doc.file, f"p{p_no}")
        records += got

    seen = [r["project_name"] for r, _ in records]
    if names is not None:
        missing = sorted(set(names) - set(seen))
        if missing:
            raise ExtractionError(f"{where}: roster projects without a row: {missing}")

    last_page, last_table, _ = pieces[-1]
    ext, nucleus, note_ref = _note(doc, part_spec(slot_spec, "extended_family_note"),
                                   last_page, last_table.bbox[3], out)
    others = [n for n in match.parts.get("extended_family_note") or []]
    if len(others) > 1:
        out.note("extended_family_note", "", "printed again elsewhere, not used",
                 f"{len(others)} copies in the annex", doc.file,
                 ", ".join(n.ref for n in others))
    for rec, rec_ref in records:
        out.add({"release": release, **rec, "extended_family_ceiling_sgd": ext,
                 "family_nucleus_ceiling_sgd": nucleus}, doc.file, f"{rec_ref}; {note_ref}")
    return out
