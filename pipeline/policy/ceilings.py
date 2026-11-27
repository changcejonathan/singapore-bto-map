"""Income-ceiling versions, built from each release's extracted annex table.

Releases are taken in order. A release joins the previous release's version when every
category both print has the same ceiling and the extended-family and family-nucleus figures
are equal; otherwise it starts a new version. If a release prints a category the version
doesn't have, while everything else is equal, the build stops to ask (user, block 4 plan),
unless settings.yaml income_ceiling_additions records the decision to add it. An addition
also needs every release already in the version to have offered no flat of that category
(their supply_pricing), which is why their annex column was blank. The added category's
source_ref cites the release that printed it, and the version's notes say so.

Naming: INCOME_CEILINGS_<YYYY-MM>, where YYYY-MM is the month a captured source says the
values took effect, or else the first release that printed them (the registry notes say
which). effective_from is filled only from a captured source: the 22 August 2026
announcement, whose Table A1 'Revised' row and note must equal a version for that version
to take its date ("apply for an HFE letter from 24 August 2026").
"""
import re
from dataclasses import dataclass, field
from datetime import datetime

from pipeline.documents import squash
from pipeline.extractors.common import header_cells, money

# Announcement Table A1 column heading text -> the BTO categories it covers. Columns for
# resale, loans and ECs are not BTO categories and are only logged.
ANNOUNCEMENT_COLUMNS = [("CCA", ["CCA"]), ("Short", ["2-room Flexi short lease"]),
                        ("99-", ["2-room Flexi 99-year lease"]),
                        ("3- room", ["3-room", "4-room", "5-room"])]


# Ceiling categories that are also supply_pricing flat types under the same name (CCA and
# the two 2-room Flexi leases are not), so "offered none" can be checked for an addition.
SAME_NAME_FLAT_TYPES = {"3-room", "4-room", "5-room", "3Gen"}


class PolicyError(Exception):
    pass


@dataclass
class Version:
    first_release: str
    ceilings: dict                  # category -> int
    extended: int
    nucleus: int
    releases: list = field(default_factory=list)
    refs: dict = field(default_factory=dict)       # category -> "<file> <ref>"
    files: list = field(default_factory=list)      # (release, source_file)
    policy_id: str = ""
    effective_from: str = ""
    superseded_by: str = ""
    notes: list = field(default_factory=list)


def release_values(release, rows):
    """(ceilings, extended, nucleus, refs, file) of one release's interim rows."""
    ceilings, refs, ext, nuc, files = {}, {}, set(), set(), set()
    for r in rows:
        value = int(r["ceiling_sgd"])
        if ceilings.setdefault(r["category"], value) != value:
            raise PolicyError(f"{release}: {r['category']} differs between projects")
        refs.setdefault(r["category"], f"{r['source_file']} {r['source_ref']}")
        ext.add(int(r["extended_family_ceiling_sgd"]))
        nuc.add(int(r["family_nucleus_ceiling_sgd"]))
        files.add(r["source_file"])
    if not rows:
        raise PolicyError(f"{release}: no income-ceiling rows")
    if len(ext) != 1 or len(nuc) != 1 or len(files) != 1:
        raise PolicyError(f"{release}: expected one note and one annex, got {ext}, {nuc}, {files}")
    return ceilings, ext.pop(), nuc.pop(), refs, files.pop()


def _addition(additions, version, category, release):
    hits = [a for a in additions or []
            if (str(a.get("version_first_release")), a.get("category"), str(a.get("from_release")))
            == (version.first_release, category, release)]
    return hits[0] if len(hits) == 1 else None


def group(by_release, additions=None, offered=None):
    """[Version] from {release: interim rows}, releases in order. Raises PolicyError.

    additions: settings.yaml income_ceiling_additions. offered: {release: set of flat types
    in its supply_pricing}, needed only when an addition applies."""
    versions = []
    for release in sorted(by_release):
        ceilings, ext, nuc, refs, file = release_values(release, by_release[release])
        v = versions[-1] if versions else None
        if v is not None:
            shared = set(ceilings) & set(v.ceilings)
            changed = sorted(c for c in shared if ceilings[c] != v.ceilings[c])
            if not changed and (ext, nuc) == (v.extended, v.nucleus):
                new = sorted(set(ceilings) - set(v.ceilings))
                undecided = [c for c in new if _addition(additions, v, c, release) is None]
                if undecided:
                    new = undecided
                    raise PolicyError(
                        f"{release} prints {new} at {[ceilings[c] for c in new]}, which the "
                        f"version first printed in {v.first_release} doesn't have; every other "
                        f"figure is the same. A version is never changed after it is built, "
                        f"so this needs a decision: add the category to that version (citing "
                        f"{release}'s annex), or start a new version.")
                for c in new:
                    a = _addition(additions, v, c, release)
                    if c not in SAME_NAME_FLAT_TYPES:
                        raise PolicyError(f"{c}: no supply_pricing flat type of the same name, so "
                                          f"'offered no {c}' can't be checked; add it by hand")
                    for earlier in v.releases:
                        types = (offered or {}).get(earlier)
                        if types is None:
                            raise PolicyError(f"{earlier}: no supply_pricing to show it offered "
                                              f"no {c}, needed to add {c} from {release}")
                        if c in types:
                            raise PolicyError(f"{earlier} offered {c} but printed no {c} ceiling; "
                                              f"the addition from {release} doesn't apply")
                    v.ceilings[c] = ceilings[c]
                    v.refs[c] = refs[c]
                    v.notes.append(
                        f"{c} added from {release} ({refs[c]}): {', '.join(v.releases)} offered "
                        f"no {c}, so printed it blank; decided {a.get('decided')}: "
                        f"{' '.join(str(a.get('source_note', '')).split())}")
                v.releases.append(release)
                v.files.append((release, file))
                continue
        versions.append(Version(release, ceilings, ext, nuc, [release], refs, [(release, file)]))
    return versions


def announcement_rows(doc, table_page, bbox):
    """{'Previous': {category: int}, 'Revised': {...}} and log lines, from Table A1."""
    table = next(t for t in doc.page(table_page).find_tables() if tuple(t.bbox) == tuple(bbox))
    rows = table.extract()
    labels = [squash(r[0]) for r in rows]
    if "Previous" not in labels or "Revised" not in labels:
        raise PolicyError(f"{doc.file}: Table A1 has no Previous/Revised rows")
    n = labels.index("Previous")
    header = header_cells(rows[:n])
    out, log = {}, []
    for label in ("Previous", "Revised"):
        row = rows[labels.index(label)]
        values = {}
        for i, cell in enumerate(row[1:], start=1):
            text = squash(cell)
            if not text:
                continue
            heading = header[i]
            hits = [cats for key, cats in ANNOUNCEMENT_COLUMNS if key in heading]
            if len(hits) > 1:
                raise PolicyError(f"{doc.file}: column {heading!r} matches several categories")
            if not hits:
                log.append(f"{label} {heading!r} = {text}: not a BTO category, not compared")
                continue
            if not re.fullmatch(r"\$[\d,]+", text):
                raise PolicyError(f"{doc.file}: {label} {heading!r}: unreadable {text!r}")
            for c in hits[0]:
                values[c] = money(text[1:])
        out[label] = values
    return out, log


def _iso(day_text):
    return datetime.strptime(day_text, "%d %B %Y").date().isoformat()


def name_versions(versions, announcement):
    """Fill policy_id, effective_from, superseded_by and notes. `announcement` is None (not
    captured) or a dict: rows (from announcement_rows), extended (int, int), date_text,
    date_file, table_file. Returns log lines."""
    log = []
    for v in versions:
        printed = ", ".join(v.releases)
        v.notes.append(f"printed in the administrative annex of {printed}")
        if announcement:
            for label in ("Previous", "Revised"):
                row = announcement["rows"][label]
                shared = sorted(set(row) & set(v.ceilings))
                equal = shared and all(row[c] == v.ceilings[c] for c in shared)
                if label == "Revised":
                    equal = equal and announcement["extended"] == (v.extended, v.nucleus)
                if not equal:
                    continue
                only_v = sorted(set(v.ceilings) - set(row))
                only_a = sorted(set(row) - set(v.ceilings))
                v.notes.append(f"equals the 'Previous' row of {announcement['table_file']} "
                               f"Table A1" if label == "Previous" else
                               f"equals the 'Revised' row and note of {announcement['table_file']} "
                               f"Table A1")
                if only_v:
                    log.append(f"{v.first_release} version: {only_v} not printed in the "
                               f"announcement's Table A1, not compared")
                if only_a:
                    log.append(f"{v.first_release} version: announcement {label} also prints "
                               f"{only_a}, which this version's annexes don't")
                if label == "Revised":
                    if v.effective_from:
                        raise PolicyError("two versions equal the announcement's Revised row")
                    v.effective_from = _iso(announcement["date_text"])
                    v.notes.append(f"effective_from: {announcement['date_file']}: \"apply for "
                                   f"an HFE letter from {announcement['date_text']}\" (HFE "
                                   f"letter application date, not a release date)")
        if not v.effective_from:
            v.notes.append("effective_from not stated in any captured source")
        suffix = v.effective_from[:7] if v.effective_from else v.first_release
        v.policy_id = f"INCOME_CEILINGS_{suffix}"
        if not v.effective_from:
            v.notes.append(f"policy_id month is the first release that printed these values "
                           f"({v.first_release}), not an effective date")
    ids = [v.policy_id for v in versions]
    if len(set(ids)) != len(ids):
        raise PolicyError(f"income-ceiling policy_ids collide: {ids}")
    for a, b in zip(versions, versions[1:]):
        a.superseded_by = b.policy_id
    return log


def table_rows(versions):
    out = []
    for v in versions:
        for category in sorted(v.ceilings):
            out.append({"policy_id": v.policy_id, "category": category,
                        "ceiling_sgd": v.ceilings[category],
                        "extended_family_ceiling_sgd": v.extended,
                        "family_nucleus_ceiling_sgd": v.nucleus,
                        "source_ref": v.refs[category]})
    return out
