"""application_rates: HDB's application-rate page, one snapshot at a time, then the D4 rule.

Each rate-page snapshot is read on its own (read_snapshot):
- the page's lines (HtmlDocument.lines) give the order: a section heading, its 'as at' line,
  then its table. Every section has exactly one of each, every table belongs to a section,
  and all sections print the same 'as at' date;
- exactly one of final_statement (applications closed: "is as at 11:59pm on <date>", whose
  date must equal as_at) and provisional_statement ("the next and final update ... will be
  on <date>") decides `final`;
- columns are found by header text. The town cell is the town, then the projects, split by
  town_separator ('- ' in 2026-02, '▪' later); every project must be in the release's
  roster, in that town, with that class;
- one record per table row x applicant group. MEDIAN rows have no town, units or
  applicants. The CCA table prints one rate with no applicant group: its applicant_group is
  blank (block 4 D3), and only that table may do this.

Then select() applies the D4 rule (user, 2026-11-06) to the snapshots of one release, grouped
by as_at: provisional pages keep the latest snapshot and log the superseded ones (HDB updates
three times a day); final pages must print the same figures in every snapshot, or
extraction fails and asks. The earliest final snapshot is the one cited; later snapshots with
identical figures are logged as confirmations, never cited (user, 2026-11-07), so a refetch
doesn't move the citation. The raw files keep the full history.
"""
import re
from dataclasses import dataclass, field
from datetime import datetime

from pipeline.documents import TABLE_MARK
from pipeline.extractors.common import Extract, ExtractionError

VERSION = "1"
COLUMNS = ["release", "as_at", "final", "section", "town", "projects_printed", "project_names",
           "flat_type_printed", "units", "applicants", "applicant_group", "rate", "is_median"]
PROJECT = re.compile(r"^(?P<name>.+?) \((?P<cls>Standard|Plus|Prime)\)$")
RATE = re.compile(r"^\d+\.\d$")
COUNT = re.compile(r"^\d[\d,]*$")
CCA = "Community Care Apartments"
FIGURES = ["section", "town", "flat_type_printed", "units", "applicants", "applicant_group",
           "rate"]


@dataclass
class Snapshot:
    file: str
    retrieved_at: str
    as_at: str
    final: bool
    rows: list
    log: list = field(default_factory=list)


def _line(match):
    return int(match.ref.split()[1])


def _date(text, fmt):
    return datetime.strptime(text, fmt).date().isoformat()


def _spec(slot_spec, part):
    return next(p for p in slot_spec["signature"] if p["part"] == part)


def _sections(release, sm, doc):
    """[(heading Match, as_at Match, table Match)] in page order."""
    headings = sorted(sm.parts["section_heading"], key=_line)
    names = [h.text for h in headings]
    if len(set(names)) != len(names):
        raise ExtractionError(f"{release} {doc.file}: a section heading is printed twice: {names}")
    marker = {t.table.number: doc.lines.index(f"{TABLE_MARK}{t.table.number}")
              for t in sm.parts["rate_table"]}
    all_markers = [i for i, l in enumerate(doc.lines) if l.startswith(TABLE_MARK)]
    used, out = set(), []
    for k, h in enumerate(headings):
        start = _line(h)
        end = _line(headings[k + 1]) if k + 1 < len(headings) else len(doc.lines)
        as_ats = [a for a in sm.parts["as_at"] if start < _line(a) < end]
        tables = [t for t in sm.parts["rate_table"] if start < marker[t.table.number] < end]
        others = [i for i in all_markers if start < i < end
                  and i not in {marker[t.table.number] for t in tables}]
        if len(as_ats) != 1 or len(tables) != 1 or others:
            raise ExtractionError(
                f"{release} {doc.file}: section {h.text!r} has {len(as_ats)} 'as at' lines, "
                f"{len(tables)} rate tables and {len(others)} other tables; expected 1, 1, 0")
        if not _line(as_ats[0]) < marker[tables[0].table.number]:
            raise ExtractionError(f"{release} {doc.file}: {h.text!r}: 'as at' line after the table")
        used.add(tables[0].table.number)
        out.append((h, as_ats[0], tables[0]))
    stray = sorted(set(marker) - used)
    if stray:
        raise ExtractionError(f"{release} {doc.file}: rate tables {stray} are under no section")
    return out


def _columns(section, table, groups_allowed, out, file):
    """(header row count, {'town', 'flat_type', 'units', 'applicants': index}, [(index,
    group)]) from the header text. Raises if a header is missing or unknown."""
    rows = table.rows
    n = next((i for i, r in enumerate(rows) if r and r[0] != "Town"), len(rows))
    if n == 0 or n == len(rows):
        raise ExtractionError(f"{file} table {table.number}: no header rows or no data rows")
    header, last = rows[:n], rows[n - 1]
    widths = {len(r) for r in rows[n:]}
    if len(widths) != 1:
        raise ExtractionError(f"{file} table {table.number}: data rows of widths {sorted(widths)}")
    width = widths.pop()

    def find(label):
        hits = sorted({i for r in header for i, c in enumerate(r) if c == label and i < width})
        return hits[0] if len(hits) == 1 else None

    cols = {"town": find("Town"), "flat_type": find("Flat Type"),
            "units": find("Number of Units"), "applicants": find("Number of Applicants")}
    if cols["town"] != 0 or cols["units"] is None or cols["applicants"] is None:
        raise ExtractionError(f"{file} table {table.number}: header {header} lacks Town, "
                              f"Number of Units or Number of Applicants")
    rate_start = min((i for i, c in enumerate(header[0]) if c == "Application Rate"), default=None)
    if rate_start is None or rate_start >= width:
        raise ExtractionError(f"{file} table {table.number}: no Application Rate columns")
    if len(header[0]) != width:
        out.note("rate_table", "", "header wider than data rows",
                 f"'Application Rate' header spans {len(header[0]) - rate_start} columns, data "
                 f"rows hold {width - rate_start} rates (HTML colspan); groups read from the "
                 f"sub-header", file, f"table {table.number}")
    if len(last) >= width:
        groups = [(i, last[i]) for i in range(rate_start, width)]
        bad = [g for _, g in groups if g not in groups_allowed]
        if bad:
            raise ExtractionError(f"{file} table {table.number}: unknown applicant groups {bad}")
    elif section == CCA and len(last) == rate_start and width - rate_start == 1:
        groups = [(rate_start, "")]
        out.note("rate_table", "", "applicant_group blank",
                 "the CCA table prints one rate with no applicant group (block 4 D3)", file,
                 f"table {table.number}")
    else:
        raise ExtractionError(f"{file} table {table.number}: {width - rate_start} rate columns "
                              f"but sub-header {last}")
    return n, cols, groups


def _town_cell(cell, separator, roster, file, ref):
    """(town, [project names]) from 'Town ▪ A (Plus)▪ B (Plus)', checked against the roster."""
    pieces = [p.strip() for p in re.split(separator, cell)]
    town, projects = pieces[0], pieces[1:]
    if not town or not projects:
        raise ExtractionError(f"{file} {ref}: can't split town cell {cell!r}")
    by_name = {r["project_name"]: r for r in roster}
    names = []
    for p in projects:
        m = PROJECT.match(p)
        if not m:
            raise ExtractionError(f"{file} {ref}: project {p!r} in {cell!r} isn't 'Name (Class)'")
        r = by_name.get(m["name"])
        if r is None:
            raise ExtractionError(f"{file} {ref}: {m['name']!r} isn't in the roster")
        if (r["town"], r["classification"]) != (town, m["cls"]):
            raise ExtractionError(f"{file} {ref}: {m['name']} printed as {town}/{m['cls']}, "
                                  f"roster says {r['town']}/{r['classification']}")
        names.append(m["name"])
    return town, names


def read_snapshot(release, slot_spec, sm, doc, roster, retrieved_at=""):
    out = Extract("application_rates", VERSION, COLUMNS)
    file = doc.file
    groups_allowed = slot_spec["schema"]["applicant_group"]["allowed"]
    separator = _spec(slot_spec, "rate_table")["town_separator"]

    sections = _sections(release, sm, doc)
    as_at_rx = re.compile(_spec(slot_spec, "as_at")["pattern"])
    as_ats = {as_at_rx.search(a.text).group(1) for _, a, _ in sections}
    if len(as_ats) != 1:
        raise ExtractionError(f"{release} {file}: sections print different 'as at' dates {as_ats}")
    as_at = _date(as_ats.pop(), "%d %b %Y")

    fin = {m.text for m in sm.parts.get("final_statement") or []}
    prov = {m.text for m in sm.parts.get("provisional_statement") or []}
    if bool(fin) == bool(prov) or len(fin) > 1 or len(prov) > 1:
        raise ExtractionError(f"{release} {file}: expected exactly one of final_statement and "
                              f"provisional_statement, found {sorted(fin)} and {sorted(prov)}")
    final = bool(fin)
    stated = re.search(_spec(slot_spec, "final_statement" if final else
                             "provisional_statement")["pattern"], (fin or prov).pop()).group(1)
    if final:
        if _date(stated, "%d %B %Y") != as_at:
            raise ExtractionError(f"{release} {file}: final statement date {stated} != as at {as_at}")
        out.passed("final_statement", "", "final", f"as at 11:59pm on {stated} = sections' as_at",
                   file, sm.parts["final_statement"][0].ref)
    else:
        out.note("provisional_statement", "", "provisional",
                 f"next and final update on {stated}", file, sm.parts["provisional_statement"][0].ref)

    for heading, _, tmatch in sections:
        section, table = heading.text, tmatch.table
        ref = f"table {table.number}"
        n, cols, groups = _columns(section, table, groups_allowed, out, file)
        medians = 0
        for k, row in enumerate(table.rows[n:]):
            base = {"release": release, "as_at": as_at, "final": "true" if final else "false",
                    "section": section}
            if row[0] == "MEDIAN":
                if k != len(table.rows) - n - 1:
                    raise ExtractionError(f"{file} {ref}: MEDIAN row isn't the last row")
                if any(row[i] != "MEDIAN" for i in range(groups[0][0])):
                    raise ExtractionError(f"{file} {ref}: MEDIAN row {row}")
                medians += 1
                base.update(town="", projects_printed="", project_names="", flat_type_printed="",
                            units="", applicants="", is_median="true")
            else:
                town, names = _town_cell(row[0], separator, roster, file, ref)
                for key in ("units", "applicants"):
                    if not COUNT.match(row[cols[key]]):
                        raise ExtractionError(f"{file} {ref}: {key} {row[cols[key]]!r} in {row}")
                printed = row[cols["flat_type"]] if cols["flat_type"] is not None else ""
                if cols["flat_type"] is not None and not printed:
                    raise ExtractionError(f"{file} {ref}: blank Flat Type in {row}")
                base.update(town=town, projects_printed=row[0], project_names="; ".join(names),
                            flat_type_printed=printed,
                            units=int(row[cols["units"]].replace(",", "")),
                            applicants=int(row[cols["applicants"]].replace(",", "")),
                            is_median="false")
            for i, group in groups:
                if not RATE.match(row[i]):
                    raise ExtractionError(f"{file} {ref}: rate {row[i]!r} ({group or 'no group'}) "
                                          f"in {row} isn't a one-decimal number")
                out.add({**base, "applicant_group": group, "rate": row[i]}, file,
                        f"{ref} ({section})")
        out.passed("rate_table", "", f"{section}: rows read",
                   f"{len(table.rows) - n - medians} town rows, {medians} MEDIAN row(s), "
                   f"{len(groups)} rate column(s)", file, ref)
    out.passed("rate_table", "", "towns and projects in roster",
               f"every town cell's projects are in the roster with that town and class "
               f"(separator {separator!r})", file, "")
    return Snapshot(file, retrieved_at, as_at, final, out.rows, out.log)


def _figures(rows):
    return sorted(tuple(str(r[f]) for f in FIGURES) for r in rows)


def select(release, snapshots):
    """Extract of the kept snapshots' rows (block 4 D4). `snapshots` oldest first."""
    out = Extract("application_rates", VERSION, COLUMNS)
    by_as_at = {}
    for s in snapshots:
        by_as_at.setdefault(s.as_at, []).append(s)
    for as_at, group in sorted(by_as_at.items()):
        kinds = {s.final for s in group}
        if len(kinds) != 1:
            raise ExtractionError(
                f"{release}: as at {as_at}, {[s.file for s in group if s.final]} are final and "
                f"{[s.file for s in group if not s.final]} provisional; ask the user")
        # final: the earliest snapshot is cited, later identical ones confirm it (user,
        # 2026-11-07); provisional: the latest replaces the earlier ones
        keep = group[0] if group[0].final else group[-1]
        if keep.final:
            for s in group[1:]:
                if _figures(s.rows) != _figures(keep.rows):
                    diff = sorted(set(_figures(s.rows)) ^ set(_figures(keep.rows)))[:4]
                    raise ExtractionError(
                        f"{release}: final pages {keep.file} and {s.file} print different figures "
                        f"as at {as_at} (e.g. {diff}); final figures must not change, so the run "
                        f"stops: ask the user (block 4 D4)")
                out.note("rate_table", "", "final snapshot confirms",
                         f"same figures as the cited {keep.file} (as at {as_at}); not cited",
                         s.file, "")
        else:
            for s in group[:-1]:
                same = _figures(s.rows) == _figures(keep.rows)
                out.note("rate_table", "", "provisional snapshot superseded",
                         f"as at {as_at}: replaced by the later {keep.file} "
                         f"({'same figures' if same else 'figures differ'})", s.file, "")
        out.log += keep.log
        out.rows += keep.rows
        out.note("rate_table", "", "snapshot used",
                 f"as at {as_at}, {'final' if keep.final else 'provisional'}, {len(keep.rows)} "
                 f"records", keep.file, "")
    return out
