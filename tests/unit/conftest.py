"""A minimal repo in a temp folder: real settings.yaml, an empty manifest."""
import shutil
from pathlib import Path

import pytest

from pipeline import manifest, sources

REPO = Path(__file__).resolve().parents[2]

# Third-party fixtures kept out of git (HDB documents; docs/LEARNINGS.md) and the script that
# rebuilds each kind locally. The OneMap fixtures went with the OneMap client (osm-walks step 5).
REBUILD = {"HDB": "python tests/fixtures/make_fixtures.py (needs data/raw/)"}


def local_fixture(path, owner):
    """path, or skip the test when that untracked fixture is absent (e.g. a fresh clone)."""
    if not path.exists():
        pytest.skip(f"{owner} fixture {path.relative_to(REPO).as_posix()} is not in git; "
                    f"rebuild it with {REBUILD[owner]}")
    return path


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "config").mkdir()
    shutil.copy(REPO / "config" / "settings.yaml", tmp_path / "config" / "settings.yaml")
    (tmp_path / "data").mkdir()
    sources.write_csv(tmp_path / "data" / "manifest.csv", manifest.FIELDS, [])
    return tmp_path


def write_sources(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    full = [{**{c: "" for c in sources.SOURCE_COLUMNS}, **r} for r in rows]
    sources.write_csv(path, sources.SOURCE_COLUMNS, full)


def write_status(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    sources.write_csv(path, sources.STATUS_COLUMNS,
                      [dict(zip(sources.STATUS_COLUMNS, r)) for r in rows])
