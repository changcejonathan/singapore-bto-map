"""Launch extractors on real 2026-06 excerpts (Annex A pages and the press release body)."""
import pytest
from launch_fixtures import documents, pdf_doc, press_release, real_catalogue

from pipeline import catalogue
from pipeline.extractors import (
    hdb_resale_comparables,
    project_roster,
    subsidy_recovery,
    supply_pricing,
)
from pipeline.extractors.common import ExtractionError

R = "2026-06"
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


# ---------------------------------------------------------------- documents

def test_press_release_tables_keep_titles_and_sups():
    pr = press_release(R)
    titles = [t.title for t in pr.tables[:3]]
    assert titles[0] == "Table 1: Classification of BTO Projects on Offer in June 2026 BTO Exercise"
    assert titles[1].startswith("Table 2: Subsidy Recovery Percentages")
    t3 = pr.tables[2]
    assert t3.rows[0][4] == "Selling Price (Including Grants)"    # '^' kept out of the text
    assert t3.sups[0][4] == "^"


# ---------------------------------------------------------------- signature matching

def test_every_launch_slot_matches_once(cat, docs):
    sm = catalogue.match_slot(cat, "hdb_resale_comparables", docs)
    projects = [m.group("project") for m in sm.parts["comparables_table"]]
    assert projects == ["Sembawang Portico", "Sembawang Brook", "Woodgrove Acres",
                        "Kebun Baru Ridge", "Kebun Baru Breeze", "Lakeview Cascadia",
                        "Berlayar Rise"]
    sm = catalogue.match_slot(cat, "supply_pricing", docs)
    assert sm.one("supply_table").ref == "p1"
    assert sm.one("flexi_lease_table").ref == "p5"
    assert sm.parts["white_flat_note"] == []
    assert "supply_pricing.white_flat_note: not found (labels)" in sm.notes


def test_missing_primary_part_fails_with_slot_name(cat, tmp_path):
    docs = documents(tmp_path, R, [2, 3])          # no supply table page
    with pytest.raises(catalogue.SignatureError, match="supply_pricing: primary part supply_table"):
        catalogue.match_slot(cat, "supply_pricing", docs)


def test_part_matched_twice_fails(cat, tmp_path):
    docs = documents(tmp_path, R, [3, 3])          # the same comparables page twice
    with pytest.raises(catalogue.SignatureError, match="more than once.*Sembawang Portico"):
        catalogue.match_slot(cat, "hdb_resale_comparables", docs)


def test_part_in_another_document_is_used_and_noted(cat, tmp_path):
    docs = {"press_release": press_release(R),
            "annex_b": pdf_doc(tmp_path, R, ALL_PAGES, name="annex_b")}
    sm = catalogue.match_slot(cat, "supply_pricing", docs)
    assert sm.one("supply_table").source_name == "annex_b"
    assert "supply_pricing.supply_table: expected in annex_a, found in annex_b" in sm.notes


# ---------------------------------------------------------------- project_roster, subsidy

def test_roster(cat, docs):
    ex = run(cat, project_roster, "project_roster", docs)
    assert [(r["project_name"], r["town"], r["classification"]) for r in ex.rows][:3] == [
        ("Sembawang Portico", "Sembawang", "Standard"),
        ("Sembawang Brook", "Sembawang", "Standard"),
        ("Woodgrove Acres", "Woodlands", "Standard")]
    assert {r["release_total_units"] for r in ex.rows} == {6952}
    assert by(ex.rows, project_name="Berlayar Rise")[0]["classification"] == "Prime"


def test_subsidy_rowspan(cat, docs):
    ex = run(cat, subsidy_recovery, "subsidy_recovery", docs)
    pct = {r["project_name"]: r["subsidy_recovery_pct"] for r in ex.rows}
    # Kebun Baru Breeze shares Ridge's '8%' cell through a rowspan
    assert pct == {"Kebun Baru Ridge": 8, "Kebun Baru Breeze": 8, "Lakeview Cascadia": 10,
                   "Berlayar Rise": 14}


# ---------------------------------------------------------------- supply_pricing

def test_supply_rows(cat, docs):
    ex = run(cat, supply_pricing, "supply_pricing", docs)
    assert len(ex.rows) == 28
    assert sum(r["units"] for r in ex.rows) == 6952
    berlayar = by(ex.rows, project_name="Berlayar Rise")
    assert {r["est_wait_months"] for r in berlayar} == {"49/54"}
    flexi = by(ex.rows, project_name="Lakeview Cascadia", flat_type="2-room Flexi")
    assert [(r["floor_area_sqm"], r["internal_floor_area_sqm"], r["flat_variant"]) for r in flexi] \
        == [("40", "38", ""), ("49", "46", "")]
    brook_3gen = by(ex.rows, project_name="Sembawang Brook", flat_type="3Gen")[0]
    assert (brook_3gen["units"], brook_3gen["price_min"], brook_3gen["price_max"]) == (29, 468000, 567000)
    assert {r["lease_years"] for r in ex.rows} == {99}
    assert {r["white_option"] for r in ex.rows} == {"false"}


def test_main_price_set_stored_and_floor_finish_set_logged(cat, docs):
    ex = run(cat, supply_pricing, "supply_pricing", docs)
    portico_3 = by(ex.rows, project_name="Sembawang Portico", flat_type="3-room")[0]
    assert (portico_3["price_min"], portico_3["price_max"]) == (250000, 344000)
    logged = by(ex.log, part="floor_finish_prices", project_name="Sembawang Portico",
                item="without floor finishes: 3-room")
    assert [l["value"] for l in logged] == ["244000-338000"]
    assert logged[0]["source_ref"] == "p2 note 5"


def test_woodgrove_block_name_recovered_across_page_break(cat, docs):
    ex = run(cat, supply_pricing, "supply_pricing", docs)
    assert by(ex.log, project_name="Woodgrove Acres", item="name read from first-column strip")
    leases = by(ex.log, project_name="Woodgrove Acres", item="check: leases in order")
    assert leases[0]["value"] == "15 20 25 30 35 40 45 99"
    # Sembawang Brook keeps its own 99-year prices (the PoC bug overwrote them)
    assert by(ex.log, project_name="Sembawang Brook", item="lease 99 2R Flexi (Type 2)")[0]["value"] \
        == "164000-218000"


def test_block_without_a_name_fails(cat, docs, monkeypatch):
    monkeypatch.setattr(supply_pricing, "strip_text", lambda page, box: "")
    with pytest.raises(ExtractionError, match="has no project name"):
        run(cat, supply_pricing, "supply_pricing", docs)


def test_lease_table_99_year_rows_must_equal_supply(cat, docs, monkeypatch):
    real = supply_pricing.supply_rows

    def tampered(*args):
        markers = real(*args)
        out = args[-1]
        by(out.rows, project_name="Woodgrove Acres", flat_type="2-room Flexi")[0]["price_max"] = 171000
        return markers
    monkeypatch.setattr(supply_pricing, "supply_rows", tampered)
    with pytest.raises(ExtractionError, match="Woodgrove Acres 99-year rows"):
        run(cat, supply_pricing, "supply_pricing", docs)


# ---------------------------------------------------------------- hdb_resale_comparables

def test_comparables(cat, docs):
    ex = run(cat, hdb_resale_comparables, "hdb_resale_comparables", docs)
    assert len(ex.rows) == 21
    p5 = by(ex.rows, project_name="Sembawang Portico", flat_type="5-room")[0]
    assert (p5["resale_price_min"], p5["resale_price_max"], p5["resale_floor_area_sqm"]) == \
        (685000, 820000, "113 sqm - 116 sqm")
    assert p5["comparable_remaining_lease_years"] == 93
    assert p5["comparable_lease_note"].startswith("The remaining leases for 2-room, 3-room")
    ridge3 = by(ex.rows, project_name="Kebun Baru Ridge", flat_type="3-room")[0]
    assert ridge3["no_comparables"] == "true"
    assert ridge3["resale_price_min"] == "" and ridge3["comparable_remaining_lease_years"] == ""
    assert not by(ex.rows, project_name="Sembawang Brook", flat_type="3Gen")


def test_comparables_continuation_belongs_to_woodgrove(cat, docs):
    ex = run(cat, hdb_resale_comparables, "hdb_resale_comparables", docs)
    wood = by(ex.rows, project_name="Woodgrove Acres")
    assert [(r["flat_type"], r["source_ref"]) for r in wood] == [
        ("2-room Flexi", "p3 Table A(1)(d)"), ("3-room", "p3 Table A(1)(d)"),
        ("4-room", "p4 Table A(1)(d)"), ("5-room", "p4 Table A(1)(d)")]
    assert wood[3]["resale_price_max"] == 815188
    assert wood[3]["comparable_remaining_lease_years"] == 92


def test_headerless_table_without_open_project_fails(cat, tmp_path):
    docs = documents(tmp_path, R, [4, 5])          # p4 starts with Woodgrove's continuation
    with pytest.raises(ExtractionError, match="headerless comparables table"):
        run(cat, hdb_resale_comparables, "hdb_resale_comparables", docs)


def test_plain_text_rule_catches_the_swallowed_note(cat, docs, monkeypatch):
    """The block 3 bug: an unanchored '#' pattern started at the header's 'Resale Flats#'
    and put the whole table in comparable_lease_note. Rebuild that output and check the
    slots.yaml plain_text rule fails it, while the fixed output passes."""
    import re

    from pipeline.validate.rules import plain_text
    rule = next(r for r in cat.slots["hdb_resale_comparables"]["validation"]
                if r["rule"] == "plain_text")

    fixed = run(cat, hdb_resale_comparables, "hdb_resale_comparables", docs)
    assert plain_text("hdb_resale_comparables", rule, fixed.rows, {})[0]

    monkeypatch.setattr(hdb_resale_comparables, "NOTE",
                        re.compile(r"#\s*(.+?making a comparison\.)", re.S))
    buggy = run(cat, hdb_resale_comparables, "hdb_resale_comparables", docs)
    assert buggy.rows[0]["comparable_lease_note"].startswith("$142,000 - $225,000")
    ok, detail = plain_text("hdb_resale_comparables", rule, buggy.rows, {})
    assert not ok
    assert "Sembawang Portico 2-room Flexi: 564 chars, contains" in detail
    # Every swallowed note fails. Woodgrove's and Lakeview's notes are on the page after
    # their headers, so even the buggy pattern read them correctly, and they pass.
    swallowed = [r for r in buggy.rows if "$" in r["comparable_lease_note"]]
    assert len(detail.split("; ")) == len(swallowed) == 15
    correct = {r["project_name"] for r in buggy.rows if r not in swallowed}
    assert correct == {"Woodgrove Acres", "Lakeview Cascadia"}
    assert [r["comparable_lease_note"] for r in buggy.rows if r not in swallowed] ==         [r["comparable_lease_note"] for r in fixed.rows if r["project_name"] in correct]
