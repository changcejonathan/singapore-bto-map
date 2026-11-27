"""Which snapshot each derived table reads (block 5, user 2026-11-06: pin inputs per release).

A frozen release (data/processed/frozen/<release>/inputs.csv exists) always rebuilds from the
snapshots recorded there, never the newest. Any other release uses the snapshot chosen in
settings.yaml input_pins (user, 2026-11-07: set before freezing), else the newest manifest
row of each dataset; `freeze` then records what was read. OSM outlines are pinned per project by site_locations.osm_snapshot.
"""
from pipeline import manifest
from pipeline.sources import read_csv

INPUT_COLUMNS = ["input", "path", "sha256"]
DATASETS = ["resale_prices", "mrt_station_exits"]


class InputError(Exception):
    pass


def frozen_dir(root, release):
    return root / "data" / "processed" / "frozen" / release


def pinned(root, release):
    """{input: path} from the frozen inputs.csv, or None if the release isn't frozen."""
    path = frozen_dir(root, release) / "inputs.csv"
    if not path.exists():
        return None
    return {r["input"]: r["path"] for r in read_csv(path)[1]}


def newest(root, source_name):
    rows = [r for r in manifest.read(root) if r["source_name"] == source_name
            and r["path"].startswith("data/raw/datagovsg/")]
    if not rows:
        raise InputError(f"no manifest row for dataset {source_name}")
    return max(rows, key=lambda r: r["retrieved_at"])


def chosen(root, release):
    """{input: path} from settings.yaml input_pins for a release not yet frozen (user,
    2026-11-07), or {}."""
    from pipeline.config import load_settings
    pins = (load_settings(root).get("input_pins") or {}).get(release) or {}
    bad = sorted(set(pins) - set(DATASETS))
    if bad:
        raise InputError(f"settings.yaml input_pins {release}: unknown inputs {bad}")
    return pins


def resolve(root, release, source_name):
    """(path, manifest row) of the snapshot `source_name` this release reads; sha256 checked.
    Frozen: the inputs.csv pin. Otherwise settings.yaml input_pins if set, else the newest."""
    pins = pinned(root, release)
    rows = manifest.read(root)
    if pins is not None:
        if source_name not in pins:
            raise InputError(f"{release} is frozen but inputs.csv pins no {source_name}")
        row = next((r for r in rows if r["path"] == pins[source_name]), None)
        if row is None:
            raise InputError(f"pinned {pins[source_name]} has no manifest row")
    elif source_name in chosen(root, release):
        path = chosen(root, release)[source_name]
        row = next((r for r in rows if r["path"] == path and r["source_name"] == source_name),
                   None)
        if row is None:
            raise InputError(f"settings.yaml input_pins {release} {source_name}: {path} has no "
                             f"{source_name} manifest row")
    else:
        row = newest(root, source_name)
    manifest.verify(root, [row])
    return row["path"], row
