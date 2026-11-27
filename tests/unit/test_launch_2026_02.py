"""Launch extractors on real 2026-02 excerpts: the Redhill Peaks footnote, a release that is
BTO plus SBF (only BTO may reach the tables), Table 3 rows per project, a '#' note whose
closing words break across lines, and the SBF income-ceiling table kept out of the match."""
import pytest
from launch_fixtures import documents, pdf_doc, press_release, real_catalogue

from pipeline import catalogue
from pipeline.extractors import hdb_resale_comparables, project_roster, supply_pricing
from pipeline.validate import launch_checks

R = "2026-02"
ALL_PAGES = [1, 2, 3, 4, 5, 6]


@pytest.fixture(scope="module")
def cat():
    return real_catalogue()


@pytest.fixture
def docs(tmp_path):
    return documents(tmp_path, R, ALL_PAGES)


def run(cat, module, slot, docs):
    sm = catalogue.match_slot(cat, slot, docs)
    return module.extract(R, cat.slots[slot], sm, docs)


def by(rows, **kw):
    return [r for r in rows if all(str(r[k]) == str(v) for k, v in kw.items())]


def strings(rows):
    return [{k: str(v) for k, v in r.items()} for r in rows]


def test_redhill_footnote_is_a_marker_not_part_of_the_name(cat, docs):
    ex = run(cat, project_roster, "project_roster", docs)
    redhill = by(ex.rows, project_name="Redhill Peaks")
    assert len(redhill) == 1 and redhill[0]["name_markers"] == "1"
    assert not [r for r in ex.rows if r["project_name"][-1].isdigit()]


def test_release_total_is_bto_only(cat, docs):
    ex = run(cat, project_roster, "project_roster", docs)
    assert {r["release_total_units"] for r in ex.rows} == {4692}       # SBF's 4,320 isn't counted
    assert by(ex.log, item="check: lead paragraph project count = Table 1 rows")[0]["value"] == "six = 6"
    supply = run(cat, supply_pricing, "supply_pricing", docs)
    assert sum(r["units"] for r in supply.rows) == 4692


def test_sbf_table_4_is_never_matched(cat, docs):
    pr = press_release(R)
    assert any("SBF Exercise" in t.title for t in pr.tables)
    for slot in ("project_roster", "subsidy_recovery", "hdb_resale_comparables"):
        sm = catalogue.match_slot(cat, slot, docs)
        assert not [m for ms in sm.parts.values() for m in ms if "SBF" in m.text], slot


def test_note_with_line_break_in_closing_words(cat, docs):
    """Sembawang Voyage's '#' note breaks inside 'making a\\ncomparison.'; matched with
    literal spaces it ran on into Sembawang Deck's table."""
    ex = run(cat, hdb_resale_comparables, "hdb_resale_comparables", docs)
    voyage = by(ex.rows, project_name="Sembawang Voyage")
    assert {r["comparable_lease_note"] for r in voyage} == {
        "The remaining leases for 2-room, 4-room and 5-room resale comparables are about 94 "
        "years. The differences in attributes between the resale comparables and the new flats "
        "should be taken into account when making a comparison."}
    assert [r["flat_type"] for r in by(ex.rows, project_name="Sembawang Deck")] == [
        "2-room Flexi", "3-room", "4-room", "5-room"]


def test_table_3_rows_are_per_project(cat, docs):
    """Feb gives Tampines Bliss and Tampines Nova their own Table 3 rows with different
    ranges; Kim Keat Crest's 4-room row has an empty Project cell."""
    interim = {}
    for slot, module in (("project_roster", project_roster), ("supply_pricing", supply_pricing),
                         ("hdb_resale_comparables", hdb_resale_comparables)):
        interim[slot] = strings(run(cat, module, slot, docs).rows)
    sm = catalogue.match_slot(cat, "hdb_resale_comparables", docs)
    allowed = cat.slots["hdb_resale_comparables"]["schema"]["flat_type"]["allowed"]
    ok, detail, notes = launch_checks.pr_table3_matches(sm, interim, allowed)
    assert ok, detail
    assert any("Toa Payoh 4-room: Project cell '' names no project" in n for n in notes)
    bliss = by(interim["hdb_resale_comparables"], project_name="Tampines Bliss", flat_type="4-room")[0]
    nova = by(interim["hdb_resale_comparables"], project_name="Tampines Nova", flat_type="4-room")[0]
    assert (bliss["resale_price_min"], nova["resale_price_min"]) == ("688000", "738000")


def test_floor_finish_list_covers_three_projects(cat, docs):
    ex = run(cat, supply_pricing, "supply_pricing", docs)
    covered = [l["project_name"] for l in ex.log
               if l["item"] == "check: second price set covers the supply rows"]
    assert covered == ["Sembawang Deck", "Tampines Bliss", "Tampines Nova"]


def test_sbf_income_ceiling_table_is_excluded(cat, tmp_path):
    """Block 4 groundwork: Annex B p2 holds Table B(1) (BTO) and Table B(2) (SBF)."""
    annex_b = pdf_doc(tmp_path, R, [2], stem="annex_b", name="annex_b")
    spec = next(s for s in cat.slots["income_ceilings"]["signature"] if s["part"] == "ceiling_table")
    hits = catalogue.MATCHERS[("pdf_table", "pdf")]("income_ceilings", spec, annex_b)
    assert [h.text for h in hits] == ["Table B(1): Income Ceilings for Feb 2026 BTO Exercise"]
    assert "SBF Exercise" in annex_b.page_texts[0]
    assert catalogue._excluded(spec, "Table B(2): Income Ceilings for Feb 2026 SBF Exercise")
