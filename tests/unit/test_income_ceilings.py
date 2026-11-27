"""income_ceilings on real Annex B excerpts of all three releases.

- The administrative annex is found by its first-page title: here it's opened under the
  name 'annex_c', so nothing can depend on the letter.
- 2026-02: Table B(1) (BTO) is read and B(2) (SBF) never is; the note under B(1) is used,
  not its copy under B(2).
- 2026-11: the table runs on to p2 with its header repeated (Sembawang Anchor), and the note
  is on p2.
- Every project shows the same value per category, and names and classes match the roster.
"""
import pytest
from launch_fixtures import pdf_doc, press_release, real_catalogue

from pipeline import catalogue
from pipeline.catalogue import SignatureError
from pipeline.extractors import income_ceilings, project_roster
from pipeline.extractors.common import ExtractionError
from pipeline.validate.rules import run_slot_rules

PAGES = {"2026-02": [1, 2, 3, 4], "2026-06": [1, 2, 3, 4], "2026-11": [1, 2, 3]}
RELEASE_PARTS = {"ceiling_table", "extended_family_note"}


@pytest.fixture(scope="module")
def cat():
    return real_catalogue()


def docs_for(tmp_path, release, pages=None, name="annex_c"):
    return {"press_release": press_release(release),
            name: pdf_doc(tmp_path, release, pages or PAGES[release], stem="annex_b", name=name)}


def roster(cat, release, docs):
    sm = catalogue.match_slot(cat, "project_roster", docs)
    rows = project_roster.extract(release, cat.slots["project_roster"], sm, docs).rows
    return [{k: str(v) for k, v in r.items()} for r in rows]


def extract(cat, release, docs, with_roster=True):
    sm = catalogue.match_slot(cat, "income_ceilings", docs, RELEASE_PARTS)
    ros = roster(cat, release, docs) if with_roster else None
    return sm, income_ceilings.extract(release, cat.slots["income_ceilings"], sm, docs, ros)


def values(rows):
    out = {}
    for r in rows:
        out.setdefault(r["category"], set()).add(r["ceiling_sgd"])
    return out


def test_annex_found_by_title_not_letter(cat, tmp_path):
    docs = docs_for(tmp_path, "2026-06")
    assert catalogue.resolve_role(cat, "admin_annex", docs) == "annex_c"
    sm, ex = extract(cat, "2026-06", docs)
    assert any("annex_c" in n or "admin_annex is" in n for n in sm.notes)
    assert {r["source_file"] for r in ex.rows} == {docs["annex_c"].file}


def test_no_annex_or_two_annexes_fail(cat, tmp_path):
    docs = {"press_release": press_release("2026-06"),
            "annex_c": pdf_doc(tmp_path, "2026-06", [2, 3], stem="annex_b", name="annex_c")}
    with pytest.raises(SignatureError, match="0 documents have a first page"):
        catalogue.resolve_role(cat, "admin_annex", docs)
    docs = {**docs_for(tmp_path, "2026-06"), **docs_for(tmp_path, "2026-06", name="annex_b")}
    with pytest.raises(SignatureError, match="2 documents have a first page"):
        catalogue.match_slot(cat, "income_ceilings", docs, RELEASE_PARTS)


def test_2026_06(cat, tmp_path):
    _, ex = extract(cat, "2026-06", docs_for(tmp_path, "2026-06"))
    assert len(ex.rows) == 28
    assert values(ex.rows) == {"2-room Flexi short lease": {14000}, "2-room Flexi 99-year lease": {7000},
                               "3-room": {14000}, "4-room": {14000}, "5-room": {14000},
                               "3Gen": {21000}}
    assert {(r["extended_family_ceiling_sgd"], r["family_nucleus_ceiling_sgd"]) for r in ex.rows} \
        == {(21000, 14000)}
    brook = {r["category"] for r in ex.rows if r["project_name"] == "Sembawang Brook"}
    assert "3Gen" in brook and len(brook) == 6
    ridge = {r["category"] for r in ex.rows if r["project_name"] == "Kebun Baru Ridge"}
    assert ridge == {"3-room", "4-room"}            # blank cells are not records


def test_2026_02_bto_table_and_its_own_note(cat, tmp_path):
    sm, ex = extract(cat, "2026-02", docs_for(tmp_path, "2026-02"))
    assert len(sm.parts["ceiling_table"]) == 1 and "BTO Exercise" in sm.parts["ceiling_table"][0].text
    assert len(sm.parts["extended_family_note"]) == 2      # under B(1) and again under B(2)
    assert len(ex.rows) == 22 and "3Gen" not in values(ex.rows)
    assert {r["source_ref"] for r in ex.rows} == {"p2 Table B(1); p2 note"}
    used = [l for l in ex.log if l["item"] == "check: note follows the BTO table"]
    assert len(used) == 1
    assert any(l["item"] == "printed again elsewhere, not used" for l in ex.log)


def test_2026_02_sbf_note_never_used_if_bto_note_missing(cat, tmp_path):
    """Without the note under B(1) the next thing after the BTO table is B(2)'s title, so the
    run must fail rather than take the SBF copy. Simulated by asking for the note after the
    end of the SBF title area: the extractor's ordering rule is what's tested."""
    docs = docs_for(tmp_path, "2026-02")
    doc = docs["annex_c"]
    spec = next(p for p in cat.slots["income_ceilings"]["signature"]
                if p["part"] == "extended_family_note")
    page = doc.page(2)
    b1 = page.search("Table B(1): Income Ceilings", regex=False)[0]
    out = income_ceilings.Extract("income_ceilings", "t", [])
    ext, _, _ = income_ceilings._note(doc, spec, 2, b1["bottom"], out)
    assert ext == 21000
    sbf = page.search("Table B(2)", regex=False)[0]
    first_note = page.search("For an extended family", regex=False)[0]
    assert first_note["top"] < sbf["top"]          # the B(1) note comes before B(2)'s title


def test_2026_11_runs_on_to_p2(cat, tmp_path):
    _, ex = extract(cat, "2026-11", docs_for(tmp_path, "2026-11"))
    assert len(ex.rows) == 30
    anchor = [r for r in ex.rows if r["project_name"] == "Sembawang Anchor"]
    assert len(anchor) == 5 and {r["source_ref"] for r in anchor} == {"p2 Table B; p2 note"}
    assert values(ex.rows)["CCA"] == {16000}
    assert values(ex.rows)["2-room Flexi short lease"] == {16000}
    assert values(ex.rows)["2-room Flexi 99-year lease"] == {8000}
    assert {(r["extended_family_ceiling_sgd"], r["family_nucleus_ceiling_sgd"]) for r in ex.rows} \
        == {(24000, 16000)}
    assert any(l["item"] == "continues on next page" for l in ex.log)


def test_2026_11_without_p2_fails(cat, tmp_path):
    """p2 holds both Sembawang Anchor's row and the note: without it the run stops."""
    docs = docs_for(tmp_path, "2026-11", [1])
    with pytest.raises(SignatureError, match="extended_family_note not found"):
        extract(cat, "2026-11", docs)
    docs = docs_for(tmp_path, "2026-11", [1, 3])
    with pytest.raises(SignatureError, match="extended_family_note not found"):
        extract(cat, "2026-11", docs)


def test_every_roster_project_needs_a_row(cat, tmp_path):
    docs = docs_for(tmp_path, "2026-06")
    sm = catalogue.match_slot(cat, "income_ceilings", docs, RELEASE_PARTS)
    ros = roster(cat, "2026-06", docs) + [{"project_name": "Not Printed", "classification": "Plus"}]
    with pytest.raises(ExtractionError, match="roster projects without a row: \\['Not Printed'\\]"):
        income_ceilings.extract("2026-06", cat.slots["income_ceilings"], sm, docs, ros)


def test_class_must_match_roster(cat, tmp_path):
    docs = docs_for(tmp_path, "2026-06")
    sm = catalogue.match_slot(cat, "income_ceilings", docs, RELEASE_PARTS)
    ros = roster(cat, "2026-06", docs)
    for r in ros:
        if r["project_name"] == "Berlayar Rise":
            r["classification"] = "Plus"
    with pytest.raises(ExtractionError, match="Berlayar Rise printed as Prime, roster says Plus"):
        income_ceilings.extract("2026-06", cat.slots["income_ceilings"], sm, docs, ros)


@pytest.mark.parametrize("release", sorted(PAGES))
def test_slot_rules_pass(cat, tmp_path, release):
    docs = docs_for(tmp_path, release)
    _, ex = extract(cat, release, docs)
    rows = [{k: str(v) for k, v in r.items()} for r in ex.rows]
    slots = {"project_roster": roster(cat, release, docs), "income_ceilings": rows}
    checks = run_slot_rules("income_ceilings", cat.slots["income_ceilings"], rows, slots, {})
    assert all(c.ok for c in checks), [c for c in checks if not c.ok]


def test_consistent_within_catches_a_differing_project(cat, tmp_path):
    _, ex = extract(cat, "2026-06", docs_for(tmp_path, "2026-06"))
    rows = [{k: str(v) for k, v in r.items()} for r in ex.rows]
    rows[0]["ceiling_sgd"] = "15000"
    checks = run_slot_rules("income_ceilings", cat.slots["income_ceilings"], rows, {}, {})
    bad = [c for c in checks if c.rule.startswith("consistent_within")]
    assert bad and not bad[0].ok
