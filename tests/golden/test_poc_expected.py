"""tests/golden/poc_expected/ must equal what make_poc_expected.py writes from the PoC, and must
hold nothing the PoC got from OneMap. The first check runs only where the PoC is present (the
private archive); the second runs everywhere."""
import importlib.util

import pytest
from conftest import REPO

EXPECTED = REPO / "tests" / "golden" / "poc_expected"


def _maker():
    spec = importlib.util.spec_from_file_location("make_poc_expected", EXPECTED / "make_poc_expected.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.skipif(not (REPO / "poc_pipeline").exists(), reason="the PoC is in the private archive only")
def test_committed_files_equal_the_maker_output():
    want = _maker().expected()
    have = {p.name for p in EXPECTED.iterdir() if p.suffix in (".csv", ".geojson")}
    assert have == set(want)
    for name, text in want.items():
        assert (EXPECTED / name).read_text(encoding="utf-8") == text, name


def test_no_onemap_columns_or_properties():
    for p in EXPECTED.iterdir():
        if p.suffix in (".csv", ".geojson"):
            text = p.read_text(encoding="utf-8")
            head = text.splitlines()[0]
            assert not {"lat", "lon", "location_method", "walk"} & set(head.split(",")), p.name
            assert "onemap" not in text.lower(), p.name
