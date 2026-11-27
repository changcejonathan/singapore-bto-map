"""Launch extractors on real 2026-11 excerpts: the 13-column supply table with its 4-row
header, the CCA and balcony rows, White flats, floor-area ranges, the 9-column comparables
table, a lease table that continues without its header, and the logged-only parts kept as
'present, not parsed'."""
import pytest
from launch_fixtures import documents, real_catalogue

from pipeline import catalogue
from pipeline.extractors import (
    hdb_resale_comparables,
    project_roster,
    subsidy_recovery,
    supply_pricing,
)
from pipeline.extractors.common import ExtractionError

R = "2026-11"
ALL_PAGES = [1, 2, 3, 4, 5, 6, 7]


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


def test_roster_and_subsidy(cat, docs):
    roster = run(cat, project_roster, "project_roster", docs)
    assert len(roster.rows) == 7 and {r["release_total_units"] for r in roster.rows} == {7964}
    assert by(roster.rows, project_name="Toa Payoh Hillside")[0]["classification"] == "Prime"
    sub = run(cat, subsidy_recovery, "subsidy_recovery", docs)
    assert {r["project_name"]: r["subsidy_recovery_pct"] for r in sub.rows} == {
        "Bayshore Sails": 9, "Bayshore Oasis": 9, "Merpati Meadow": 8, "Toa Payoh Hillside": 11}


def test_supply_columns_found_by_position(cat, docs):
    """Header cells and data cells sit in different pdfplumber columns in 2026-11; by index
    the waits and floor areas would come out blank or shifted."""
    ex = run(cat, supply_pricing, "supply_pricing", docs)
    assert len(ex.rows) == 31 and sum(r["units"] for r in ex.rows) == 7964
    anchor = by(ex.rows, project_name="Sembawang Anchor", flat_type="5-room")[0]
    assert (anchor["est_wait_months"], anchor["floor_area_sqm"], anchor["internal_floor_area_sqm"],
            anchor["units"], anchor["price_min"]) == ("34", "113", "110", 417, 479000)
    assert {r["est_wait_months"] for r in by(ex.rows, project_name="Chencharu Acres")} == {"39 / 41"}


def test_cca_balcony_and_floor_area_ranges(cat, docs):
    ex = run(cat, supply_pricing, "supply_pricing", docs)
    cca = by(ex.rows, flat_type="Community Care Apartment")[0]
    assert (cca["project_name"], cca["flat_type_printed"], cca["lease_years"], cca["units"],
            cca["price_min"], cca["price_max"]) == ("Toa Payoh Hillside", "CCA (40-yr Lease)", 40,
                                                   256, 151000, 192000)
    balcony = by(ex.rows, flat_variant="with balcony")[0]
    assert (balcony["flat_type"], balcony["flat_type_printed"], balcony["units"],
            balcony["floor_area_sqm"]) == ("4-room", "4-room (with balcony)", 156, "93")
    sails = by(ex.rows, project_name="Bayshore Sails", flat_type="2-room Flexi")[0]
    assert (sails["floor_area_sqm"], sails["floor_area_min_sqm"], sails["floor_area_max_sqm"],
            sails["internal_floor_area_sqm"], sails["internal_floor_area_min_sqm"],
            sails["internal_floor_area_max_sqm"]) == ("38 - 40", 38, 40, "36 - 38", 36, 38)


def test_white_flat_option(cat, docs):
    ex = run(cat, supply_pricing, "supply_pricing", docs)
    dew = {r["flat_type"]: (r["white_option"], r["white_price_reduction_sgd"])
           for r in by(ex.rows, project_name="Plantation Dew")}
    assert dew == {"2-room Flexi": ("false", ""), "3-room": ("true", 6000),
                   "4-room": ("true", 8600), "5-room": ("true", 9000), "3Gen": ("false", "")}
    assert {r["white_option"] for r in ex.rows if r["project_name"] != "Plantation Dew"} == {"false"}
    # prices stay as printed: no reduction is subtracted
    assert by(ex.rows, project_name="Plantation Dew", flat_type="3-room")[0]["price_min"] == 266000


def test_logged_only_parts_present_not_parsed(cat, docs):
    ex = run(cat, supply_pricing, "supply_pricing", docs)
    finish = by(ex.log, part="floor_finish_prices", item="present, not parsed")
    assert [l["project_name"] for l in finish] == ["Sembawang Anchor"]
    assert finish[0]["value"].startswith("Prices at Sembawang Anchor include")
    assert by(ex.log, part="cca_lease_table", item="present, not parsed")[0]["source_ref"] == \
        "p7 Table A(1)(j)"


def test_lease_table_continues_without_header(cat, docs):
    ex = run(cat, supply_pricing, "supply_pricing", docs)
    cont = by(ex.log, item="check: headerless page-break continuation")
    assert [(l["project_name"], l["source_ref"]) for l in cont] == [("Bayshore Oasis", "p7 Table A(1)(i)")]
    oasis = by(ex.log, project_name="Bayshore Oasis", item="check: leases in order")
    assert oasis[0]["value"] == "15 20 25 30 35 40 45 99"
    # the CCA lease table below it on p7 is not read as more lease-table rows
    assert by(ex.log, project_name="Toa Payoh Hillside", item="lease 99 2R Flexi (Type 2)")[0]["value"] \
        == "301000-400000"


def test_continuation_with_misaligned_columns_is_not_accepted(cat, docs, monkeypatch):
    monkeypatch.setattr(supply_pricing, "_same_columns", lambda a, b, tolerance=2: False)
    with pytest.raises(ExtractionError, match="lease table blocks"):
        run(cat, supply_pricing, "supply_pricing", docs)


def test_comparables_nine_column_table(cat, docs):
    ex = run(cat, hdb_resale_comparables, "hdb_resale_comparables", docs)
    assert len(ex.rows) == 21
    tph = {r["flat_type"]: r for r in by(ex.rows, project_name="Toa Payoh Hillside")}
    assert set(tph) == {"2-room Flexi", "4-room"}            # no CCA or balcony row is printed
    assert tph["2-room Flexi"]["no_comparables"] == "true"
    assert (tph["4-room"]["resale_price_min"], tph["4-room"]["resale_price_max"],
            tph["4-room"]["resale_floor_area_sqm"]) == (820000, 1200000, "93 sqm")
    assert by(ex.rows, project_name="Plantation Dew", flat_type="2-room Flexi")[0][
        "resale_floor_area_sqm"] == "37 sqm - 47 sqm"
