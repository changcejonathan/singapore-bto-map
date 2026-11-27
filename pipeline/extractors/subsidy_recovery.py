"""subsidy_recovery: press release Table 2, one row per Plus or Prime project."""
import re

from pipeline.extractors.common import (
    Extract,
    ExtractionError,
    column_index,
    header_cells,
    part_spec,
    strip_markers,
)

VERSION = "1"
COLUMNS = ["release", "project_name", "classification", "subsidy_recovery_pct"]
CLASS = re.compile(r"(Plus|Prime)(?: Projects?)?")
PCT = re.compile(r"(\d+)%")


def extract(release, slot_spec, sm, documents):
    out = Extract("subsidy_recovery", VERSION, COLUMNS)
    m = sm.one("subsidy_table")
    table = m.table
    cols = column_index(header_cells(table.rows[:1]), part_spec(slot_spec, "subsidy_table")["columns"])
    for row in table.rows[1:]:
        cls = CLASS.fullmatch(row[cols["Classification"]])
        pct = PCT.fullmatch(row[cols["Subsidy Recovery Percentage"]])
        name, markers = strip_markers(row[cols["Project"]])
        if not (cls and pct and name):
            raise ExtractionError(f"{m.file} {m.ref}: unreadable row {row}")
        if markers:
            out.note("subsidy_table", name, "name_markers", markers, m.file, m.ref)
        out.add({"release": release, "project_name": name, "classification": cls.group(1),
                 "subsidy_recovery_pct": int(pct.group(1))}, m.file, m.ref)
    for mop in sm.parts.get("mop_sentence") or []:
        out.note("mop_sentence", "", "cross-check only (block 4)", mop.text, mop.file, mop.ref)
    return out
