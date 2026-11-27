"""Block 5: resale price levels, on a real excerpt of the resale dataset (every 2025-06 to
2026-05 sale of Woodlands 3 ROOM and Bishan 4 ROOM; tests/fixtures/make_site_fixtures.py).
Expected figures are the PoC's (poc_pipeline/resale_tiered.csv)."""
import pandas as pd
import pytest
import yaml
from conftest import REPO

from pipeline.derived import resale_levels as rl

FIX = REPO / "tests" / "fixtures" / "2026-06" / "resale_excerpt.csv"
SETTINGS = yaml.safe_load((REPO / "config" / "settings.yaml").read_text(encoding="utf-8"))
RULE = SETTINGS["resale_tier_rule"]


def excerpt():
    return pd.read_csv(FIX, dtype={"month": str, "town": str, "flat_type": str})


def full_months(data, start="2025-06", end="2026-05", per_month=None):
    """The excerpt plus filler rows so every month in the completeness span has sales (the
    completeness rule counts all towns; the excerpt has only two)."""
    months = rl.prev_months(end, 11) + [end]
    filler = [{"month": m, "town": "FILLER", "flat_type": "4 ROOM", "remaining_lease": "90 years",
               "resale_price": 1} for m in months for _ in range((per_month or {}).get(m, 100))]
    return pd.concat([data, pd.DataFrame(filler)], ignore_index=True)


def test_window_is_12_full_months_before_launch_month():
    assert rl.window("2026-06-17", 12) == ("2025-06", "2026-05")
    assert rl.window("2026-11-04", 12) == ("2025-11", "2026-10")
    assert rl.window("2026-02-04", 12) == ("2025-02", "2026-01")
    assert rl.window("2026-01-10", 12) == ("2025-01", "2025-12")


def test_lease_parsing():
    assert rl.parse_lease("61 years 04 months") == 61 + 4 / 12
    assert rl.parse_lease("61 years 01 month") == 61 + 1 / 12
    assert rl.parse_lease("94 years") == 94
    with pytest.raises(rl.ResaleError):
        rl.parse_lease("about 61")


def _sales(data, town, ftype):
    s = data[data.month.between("2025-06", "2026-05") & (data.town == town)
             & (data.flat_type == ftype)].copy()
    s["lease_yrs"] = s.remaining_lease.map(rl.parse_lease)
    return s


def test_85_plus_tier_matches_poc():
    r = rl.tiered(_sales(excerpt(), "WOODLANDS", "3 ROOM"), RULE)
    # PoC 2026-06_WOODLANDS_1 3-room: 85+, n 70, median 508944
    assert (r["tier"], r["n"], r["median"]) == ("85+", 70, 508944)
    assert r["ref_n"] == r["comparable_k"] == ""


def test_reference_tier_matches_poc():
    r = rl.tiered(_sales(excerpt(), "BISHAN", "4 ROOM"), RULE)
    # PoC 2026-06_BISHAN_1 4-room: reference, n 180, median 791444, median lease ceil 63,
    # comparable (75+) n 9, 1010000 to 1263000
    assert (r["tier"], r["ref_n"], r["ref_median"], r["ref_median_lease_years"]) == (
        "reference", 180, 791444, 63)
    assert (r["comparable_k"], r["comparable_min"], r["comparable_max"]) == (9, 1010000, 1263000)
    assert r["n"] == r["median"] == ""          # never shown as a typical price


def test_none_tier_has_count_and_range_only():
    s = _sales(excerpt(), "BISHAN", "4 ROOM").head(5)
    r = rl.tiered(s, RULE)
    assert r["tier"] == "none" and r["n"] == r["median"] == r["ref_n"] == ""
    assert r["comparable_k"] == int((s.lease_yrs >= 75).sum())


def test_completeness_passes_and_fails_at_80_percent():
    data = full_months(excerpt())
    ok, detail = rl.completeness(data, "2026-05", RULE["last_month_min_share"])
    assert ok, detail
    counts = data.month.value_counts()
    med = float(pd.Series([counts[m] for m in rl.prev_months("2026-05", 11)]).median())
    keep = int(0.79 * med) - int(counts["2026-05"] - 100)   # filler rows to leave in May
    thin = full_months(excerpt(), per_month={"2026-05": max(keep, 0)})
    ok, detail = rl.completeness(thin, "2026-05", RULE["last_month_min_share"])
    assert not ok and "minimum 80%" in detail
    ok, _ = rl.completeness(data[data.month != "2026-05"], "2026-05", 0.8)
    assert not ok                                   # the last month missing altogether


def _compute(data, projects, flats):
    return rl.compute(REPO, "2026-06", "2026-06-17", projects, flats, SETTINGS,
                      data=data, path="data/raw/datagovsg/excerpt.csv")


def test_tengah_and_cca_rows_are_blank_with_a_reason():
    projects = [{"project_id": "2026-11_TENGAH_1", "town": "Tengah"}]
    flats = [{"project_id": "2026-11_TENGAH_1", "flat_type": t}
             for t in ("4-room", "Community Care Apartment")]
    rows, notes = _compute(full_months(excerpt()), projects, flats)
    four, cca = rows
    assert four["tier"] == "none" and four["median"] == "" and four["comparable_k"] == 0
    assert "No resale flats in Tengah" in four["blank_reason"]
    assert cca["tier"] == "" and cca["resale_flat_type"] == "" and "CCAs have no resale market" in cca["blank_reason"]
    assert all(r["source_ref"] == "data/raw/datagovsg/excerpt.csv" for r in rows)


def test_unknown_town_fails_as_a_possible_name_mismatch():
    projects = [{"project_id": "X_1", "town": "Kallang Whampoa"}]
    with pytest.raises(rl.ResaleError, match="name mismatch"):
        _compute(full_months(excerpt()), projects, [{"project_id": "X_1", "flat_type": "4-room"}])


def test_incomplete_window_stops():
    data = full_months(excerpt(), per_month={"2026-05": 0})
    data = data[~((data.month == "2026-05") & (data.town != "FILLER"))]
    with pytest.raises(rl.ResaleError, match="incomplete"):
        _compute(data, [{"project_id": "B_1", "town": "Bishan"}],
                 [{"project_id": "B_1", "flat_type": "4-room"}])


def test_variants_share_one_row_and_2_room_flexi_maps_to_2_room():
    projects = [{"project_id": "W_1", "town": "Woodlands"}]
    flats = [{"project_id": "W_1", "flat_type": "3-room"}, {"project_id": "W_1", "flat_type": "3-room"},
             {"project_id": "W_1", "flat_type": "2-room Flexi"}]
    rows, _ = _compute(full_months(excerpt()), projects, flats)
    assert [r["flat_type"] for r in rows] == ["3-room", "2-room Flexi"]
    assert rows[1]["resale_flat_type"] == "2 ROOM"
    assert rows[1]["note"] == "All 2-room resale flats, not only Flexi"
