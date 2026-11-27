"""A release's state, read from config/releases/<release>/status.csv.

status.csv is a log: rows are only added, and the current state is the last row
(`python -m pipeline check` validates order and evidence). Dates always come from here.
"""
from pipeline.config import releases_dir
from pipeline.sources import read_csv


class StateError(Exception):
    pass


def status_rows(root, release):
    path = releases_dir(root) / release / "status.csv"
    if not path.exists():
        raise StateError(f"no {path.relative_to(root).as_posix()}")
    return read_csv(path)[1]


def current_state(root, release):
    """The last state in status.csv, or None if the log has no rows yet."""
    rows = status_rows(root, release)
    return rows[-1]["state"] if rows else None


def releases(root, states=None):
    """Every release with a config folder (in order), optionally only those whose current
    state is in `states`."""
    folder = releases_dir(root)
    ids = sorted(p.name for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []
    if states is None:
        return ids
    return [r for r in ids if (current_state(root, r) or "") in states]
