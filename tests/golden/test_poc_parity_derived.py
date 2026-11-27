"""2026-06 derived tables must keep matching the PoC (block 5): outlines and resale tiers
(tests/golden/poc_expected/site_outlines.geojson and resale_tiered.csv). The only allowed differences are listed in
pipeline/derived/compare.py (tier none leaves n blank; tier reference keeps ref_* only). The
PoC's site points and walks came from OneMap; since 2026-06 moved to rule v3 points and OSM
walks (osm-walks step 6, user 2026-11-12) they differ on purpose, and that comparison went with
the OneMap client (step 5). Checked on the committed data/processed/derived/2026-06/ tables."""
import csv

from conftest import REPO

from pipeline.derived import compare

R = "2026-06"


def test_derived_tables_equal_the_poc():
    lines = []
    bad = compare.poc_report(REPO, R, say=lines.append, write=False)
    assert bad == 0
    items = {ln.split(":")[0].strip() for ln in lines}
    assert {"outline", "resale"} <= items and not items & {"site point", "walk"}


def test_every_derived_row_is_pinned_to_a_snapshot():
    folder = REPO / "data" / "processed" / "derived" / R
    for name, prefix in (("resale_levels", "data/raw/datagovsg/resale_prices"),
                         ("site_outlines", "data/raw/osm/2026-06/osm_site_outlines_"),
                         ("walk_to_mrt", "data/raw/datagovsg/mrt_station_exits")):
        rows = list(csv.DictReader(open(folder / f"{name}.csv", encoding="utf-8")))
        assert rows and all(r["source_ref"].startswith(prefix) for r in rows), name


def test_walks_from_the_site_point_and_gaps_over_100_m_flagged():
    walks = list(csv.DictReader(open(REPO / "data/processed/derived" / R / "walk_to_mrt.csv",
                                     encoding="utf-8")))
    assert {w["start_point"] for w in walks} == {"site_point"}
    assert {w["start_point_basis"] for w in walks} == {"osm_outline_centroid_v3"}
    over = {w["project_id"] for w in walks if int(w["start_gap_m"]) > 100}
    assert over == {"2026-06_SEMBAWANG_2", "2026-06_BUKIT-MERAH_1"}
    log = (REPO / "data/interim" / R / "extraction_log.csv").read_text(encoding="utf-8")
    assert log.count("REVIEW walk_to_mrt") == 2
    assert "REVIEW walk_to_mrt Sembawang Brook: start gap 130 m" in log
    assert "REVIEW walk_to_mrt Berlayar Rise: start gap 156 m" in log
