"""bounding_roads: '|'-separated, no spaces as keyed (user, 2026-11-06); split and trimmed."""
import csv

import pytest
from conftest import REPO

from pipeline.sites import SiteFieldError, bounding_roads


def test_split_and_trim():
    assert bounding_roads("Bayshore Drive|Bayshore Walk") == ["Bayshore Drive", "Bayshore Walk"]
    assert bounding_roads(" Merpati Road | Jalan Anggerek |Jalan Raya") == [
        "Merpati Road", "Jalan Anggerek", "Jalan Raya"]
    assert bounding_roads("Admiralty Lane") == ["Admiralty Lane"]
    assert bounding_roads("") == [] and bounding_roads(None) == []


@pytest.mark.parametrize("value", ["A||B", "A|", "|A"])
def test_empty_names_fail(value):
    with pytest.raises(SiteFieldError, match="empty road name"):
        bounding_roads(value)


def test_keyed_2026_11_values_parse():
    with open(REPO / "data" / "curated" / "site_locations.csv", newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["release"] == "2026-11"]
    assert len(rows) == 7
    for r in rows:
        roads = bounding_roads(r["bounding_roads"])
        assert 2 <= len(roads) <= 3 and all(x == x.strip() for x in roads), r["project_name"]
        assert " | " not in r["bounding_roads"]
