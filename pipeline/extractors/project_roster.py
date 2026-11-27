"""project_roster: press release Table 1 (classification, project, town) and the release
total from the lead paragraph."""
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
COLUMNS = ["release", "project_name", "town", "classification", "name_markers",
           "release_total_units"]
# The lead paragraph prints the project count as digits (2026-06 "7 projects") or a word
# (2026-02 "six", 2026-11 "seven").
NUMBER_WORDS = {w: n for n, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve".split(), start=1)}


def extract(release, slot_spec, sm, documents):
    out = Extract("project_roster", VERSION, COLUMNS)
    m = sm.one("classification_table")
    spec = part_spec(slot_spec, "classification_table")
    table = m.table
    cols = column_index(header_cells(table.rows[:1]), spec["columns"])
    label = re.compile(spec["row_labels"])

    total_m = sm.one("release_total")
    total_text = re.search(part_spec(slot_spec, "release_total")["pattern"], total_m.text)
    total = int(total_text.group(1).replace(",", ""))
    out.note("release_total", "", "lead paragraph", total_m.text, total_m.file, "lead para")

    for row, sups in zip(table.rows[1:], table.sups[1:]):
        cls_cell = row[cols["Classification"]]
        cm = label.fullmatch(cls_cell)
        if not cm:
            raise ExtractionError(f"{m.file} {m.ref}: classification {cls_cell!r} doesn't match "
                                  f"{spec['row_labels']!r}")
        name, markers = strip_markers(row[cols["Project"]])
        markers = " ".join(x for x in (markers, sups[cols["Project"]]) if x)
        town, town_markers = strip_markers(row[cols["Town"]])
        if not name or not town or town_markers:
            raise ExtractionError(f"{m.file} {m.ref}: unreadable row {row}")
        if markers:
            out.note("classification_table", name, "name_markers", markers, m.file, m.ref)
        out.add({"release": release, "project_name": name, "town": town,
                 "classification": cm.group(1), "name_markers": markers,
                 "release_total_units": total}, m.file, m.ref)

    count = re.search(r"across (\w+) projects", total_m.text).group(1)
    stated = int(count) if count.isdigit() else NUMBER_WORDS.get(count.lower())
    if stated is None:
        raise ExtractionError(f"lead paragraph project count {count!r} isn't a number")
    if stated != len(out.rows):
        raise ExtractionError(f"lead paragraph says {count} projects, {m.ref} lists {len(out.rows)}")
    out.passed("release_total", "", "lead paragraph project count = Table 1 rows",
               f"{count} = {len(out.rows)}", total_m.file, "lead para")
    return out
