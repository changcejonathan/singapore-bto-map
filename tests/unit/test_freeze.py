"""Block 5: pinned inputs and the golden freeze (user, 2026-11-06). A frozen release rebuilds
from the snapshots in its inputs.csv, never the newest, so refetching resale_prices leaves its
frozen output unchanged. Real resale rows: tests/fixtures/2026-06/resale_excerpt.csv."""
import shutil
from types import SimpleNamespace

import pandas as pd
import pytest
import yaml
from conftest import REPO, write_status

from pipeline import freeze, manifest
from pipeline.derived import inputs
from pipeline.derived import resale_levels as rl
from pipeline.sources import write_csv

R = "2026-06"
SETTINGS = yaml.safe_load((REPO / "config" / "settings.yaml").read_text(encoding="utf-8"))
SLOTS = yaml.safe_load((REPO / "config" / "slots.yaml").read_text(encoding="utf-8"))
COLUMNS = {n: t["columns"] for n, t in SLOTS["tables"].items()}
PROJECTS = [{"project_id": "2026-06_BISHAN_1", "town": "Bishan"},
            {"project_id": "2026-06_WOODLANDS_1", "town": "Woodlands"}]
FLATS = [{"project_id": "2026-06_BISHAN_1", "flat_type": "4-room"},
         {"project_id": "2026-06_WOODLANDS_1", "flat_type": "3-room"}]


def resale_snapshot(repo, name, retrieved_at, price_factor=1.0):
    """A resale_prices snapshot: the real excerpt, months filled so the window is complete,
    prices optionally scaled (a 'refetch' that changed the data)."""
    d = pd.read_csv(REPO / "tests/fixtures/2026-06/resale_excerpt.csv", dtype=str)
    d["resale_price"] = (d.resale_price.astype(float) * price_factor).round().astype(int)
    months = rl.prev_months("2026-05", 11) + ["2026-05"]
    filler = pd.DataFrame([{"month": m, "town": "FILLER", "flat_type": "4 ROOM",
                            "remaining_lease": "90 years", "resale_price": 1}
                           for m in months for _ in range(100)])
    path = repo / "data" / "raw" / "datagovsg" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.concat([d, filler]).to_csv(path, index=False, lineterminator="\n")
    rel = f"data/raw/datagovsg/{name}"
    manifest.append(repo, [{**{f: "" for f in manifest.FIELDS}, "path": rel,
                            "sha256": manifest.sha256_file(path), "bytes": path.stat().st_size,
                            "source_name": "resale_prices", "retrieved_at": retrieved_at}])
    return rel


def levels(repo):
    rows, _ = rl.compute(repo, R, "2026-06-17", PROJECTS, FLATS, SETTINGS)
    return rows


def frozen_release(repo):
    """Freeze the derived resale_levels built from the first snapshot."""
    old = resale_snapshot(repo, "resale_prices_2026-10-27.csv", "2026-10-27")
    rows = levels(repo)
    folder = inputs.frozen_dir(repo, R)
    (folder / "derived").mkdir(parents=True)
    (folder / "tables").mkdir()
    write_csv(folder / "derived" / "resale_levels.csv", COLUMNS["resale_levels"], rows)
    write_csv(folder / "inputs.csv", inputs.INPUT_COLUMNS,
              [{"input": "resale_prices", "path": old,
                "sha256": manifest.sha256_file(repo / old)}])
    return old, rows


def derived_of(rows, repo):
    return SimpleNamespace(tables={"resale_levels": rows},
                           input_rows=[{"input": "resale_prices", "path": rows[0]["source_ref"]}])


def set_pins(repo, pins):
    """Replace settings.yaml input_pins in the temp repo."""
    path = repo / "config" / "settings.yaml"
    s = yaml.safe_load(path.read_text(encoding="utf-8"))
    s["input_pins"] = pins
    path.write_text(yaml.safe_dump(s, sort_keys=False), encoding="utf-8")


@pytest.fixture(autouse=True)
def no_pins(repo):
    """The temp repo's settings.yaml is the real one, which pins 2026-06; tests here set their
    own pins."""
    set_pins(repo, {})


def test_real_settings_pin_june_resale_to_the_poc_validated_snapshot():
    assert SETTINGS["input_pins"]["2026-06"]["resale_prices"] == (
        "data/raw/datagovsg/resale_prices_2017_onwards.csv")


def test_real_settings_pin_the_refrozen_releases_to_their_first_freeze_inputs():
    # osm-walks step 6: the snapshots each first freeze's inputs.csv recorded
    exits = "data/raw/datagovsg/mrt_station_exits.geojson"
    assert SETTINGS["input_pins"]["2026-02"] == {
        "resale_prices": "data/raw/datagovsg/resale_prices_2026-11-07T0307.csv",
        "mrt_station_exits": exits}
    assert SETTINGS["input_pins"]["2026-06"]["mrt_station_exits"] == exits


def test_unfrozen_release_reads_the_newest_snapshot(repo):
    resale_snapshot(repo, "resale_prices_2026-10-27.csv", "2026-10-27")
    new = resale_snapshot(repo, "resale_prices_2026-11-07T0900.csv", "2026-11-07T09:00:00")
    assert inputs.resolve(repo, R, "resale_prices")[0] == new


def test_input_pin_overrides_the_newest_until_frozen(repo):
    old = resale_snapshot(repo, "resale_prices_2026-10-27.csv", "2026-10-27")
    new = resale_snapshot(repo, "resale_prices_2026-11-07T0900.csv", "2026-11-07T09:00:00",
                          price_factor=1.1)
    set_pins(repo, {R: {"resale_prices": old}})
    assert inputs.resolve(repo, R, "resale_prices")[0] == old
    assert {r["source_ref"] for r in levels(repo)} == {old}
    assert inputs.resolve(repo, "2026-11", "resale_prices")[0] == new   # other releases unpinned


@pytest.mark.parametrize("pins, match", [
    ({R: {"resale_prices": "data/raw/datagovsg/nope.csv"}}, "has no resale_prices manifest row"),
    ({R: {"resale_price": "x"}}, "unknown inputs"),
])
def test_bad_input_pin_stops(repo, pins, match):
    resale_snapshot(repo, "resale_prices_2026-10-27.csv", "2026-10-27")
    set_pins(repo, pins)
    with pytest.raises(inputs.InputError, match=match):
        inputs.resolve(repo, R, "resale_prices")


def test_refetching_resale_prices_leaves_frozen_output_unchanged(repo):
    old, frozen_rows = frozen_release(repo)
    # a refetch: a newer snapshot with different prices
    new = resale_snapshot(repo, "resale_prices_2026-11-07T0900.csv", "2026-11-07T09:00:00",
                          price_factor=1.1)
    assert inputs.newest(repo, "resale_prices")["path"] == new
    rebuilt = levels(repo)
    assert rebuilt == frozen_rows and rebuilt[0]["source_ref"] == old
    checks = freeze.compare_checks(repo, R, {}, derived_of(rebuilt, repo), COLUMNS)
    assert checks and all(c.ok for c in checks), checks
    # the same build from the new snapshot would differ: the pin is what keeps it equal
    shutil.rmtree(inputs.frozen_dir(repo, R))
    assert [r["median"] for r in levels(repo)] != [r["median"] for r in frozen_rows]


def test_a_rebuild_that_differs_from_frozen_fails(repo):
    _, rows = frozen_release(repo)
    changed = [dict(rows[0], median=1)] + rows[1:]
    checks = freeze.compare_checks(repo, R, {}, derived_of(changed, repo), COLUMNS)
    assert [c.rule for c in checks if not c.ok] == ["derived/resale_levels"]


def test_an_unpinned_input_fails(repo):
    _, rows = frozen_release(repo)
    d = derived_of(rows, repo)
    d.input_rows.append({"input": "mrt_station_exits", "path": "data/raw/datagovsg/x.geojson"})
    checks = freeze.compare_checks(repo, R, {}, d, COLUMNS)
    assert [c.rule for c in checks if not c.ok] == ["inputs.csv"]


def test_pinned_snapshot_changed_on_disk_fails(repo):
    old, _ = frozen_release(repo)
    (repo / old).write_text("month,town\n", encoding="utf-8")
    with pytest.raises(manifest.ManifestError, match="sha256 changed"):
        levels(repo)


def test_frozen_notes_record_the_site_point_rule(repo):
    # every release is on rule v3 since osm-walks step 6
    text = freeze.notes_text(repo, "2026-06", today="2026-11-07")
    assert "Frozen 2026-11-07." in text and "## Site point rule: v3" in text
    assert "## Site point rule: v3" in freeze.notes_text(repo, "2026-02", today="2026-11-07")


def test_freeze_refuses_an_open_release_and_an_existing_folder(repo):
    write_status(repo / "config" / "releases" / R / "status.csv",
                 [("launched", "2026-06-17", "press_release", "")])
    with pytest.raises(freeze.FreezeError, match="only a closed release"):
        freeze.freeze(repo, R, say=lambda s: None)
    inputs.frozen_dir(repo, R).mkdir(parents=True)
    with pytest.raises(freeze.FreezeError, match="never overwritten"):
        freeze.freeze(repo, R, say=lambda s: None)
