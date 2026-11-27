"""Golden freeze (block 5): python -m pipeline freeze <release>.

A closed release whose `run` exits 0 has its processed output copied to
data/processed/frozen/<release>/:
  tables/<table>.csv     data/processed/<release>/*.csv
  derived/<table>.csv    data/processed/derived/<release>/*.csv
  inputs.csv             the snapshots the derived tables read (input, path, sha256)
  NOTES.md               the freeze date and the site point rule (not compared on rebuild)

A frozen folder is never overwritten. From then on the release's derived tables read the
inputs pinned in inputs.csv (pipeline/derived/inputs.py; the OSM walking-network and barrier
snapshots among them), and every `run` compares its rebuild with the frozen files byte for
byte: any difference fails the run.
"""
import csv
import io
import shutil

from pipeline import state
from pipeline.derived import inputs
from pipeline.sources import read_csv
from pipeline.validate.rules import Check


class FreezeError(Exception):
    pass


def csv_text(columns, rows):
    """Exactly what sources.write_csv writes."""
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def compare_checks(root, release, tables, derived, columns):
    """[Check] that the rebuilt tables equal the frozen ones, if the release is frozen.
    columns: {table: its slots.yaml column list}."""
    folder = inputs.frozen_dir(root, release)
    if not folder.exists():
        return []
    out = []
    groups = [("tables", tables), ("derived", derived.tables)]
    for sub, built in groups:
        frozen = {p.stem for p in (folder / sub).glob("*.csv")}
        for name in sorted(frozen | set(built) if sub == "derived" else frozen):
            path = folder / sub / f"{name}.csv"
            if name not in built or not path.exists():
                out.append(Check("frozen", f"{sub}/{name}", False,
                                 "in the frozen output but not rebuilt" if path.exists()
                                 else "rebuilt but not in the frozen output"))
                continue
            same = path.read_text(encoding="utf-8") == csv_text(columns[name], built[name])
            out.append(Check("frozen", f"{sub}/{name}", same,
                             "rebuild equals the frozen file" if same else
                             f"rebuild differs from {path.relative_to(root).as_posix()}"))
    pinned = {(r["input"], r["path"]) for r in read_csv(folder / "inputs.csv")[1]}
    used = {(r["input"], r["path"]) for r in derived.input_rows}
    out.append(Check("frozen", "inputs.csv", used <= pinned,
                     "every input read is pinned" if used <= pinned
                     else f"read inputs not pinned: {sorted(used - pinned)}"))
    return out


def notes_text(root, release, today=None):
    """NOTES.md for a new frozen folder: the date and the site point rule it was built under
    (user, 2026-11-07). Not compared by rebuilds; only the CSVs are."""
    from datetime import date

    from pipeline.config import load_settings
    from pipeline.derived import site_location
    rule = site_location.point_rule(load_settings(root), release)
    return (f"# {release} frozen release: notes\n\n"
            f"Frozen {today or date.today().isoformat()}. Inputs pinned in `inputs.csv`.\n\n"
            f"## Site point rule: {rule}\n\n"
            f"{release} was built under site point rule {rule} (settings.yaml "
            f"site_point_rule; see pipeline/derived/site_location.py).\n\n"
            f"## Walks\n\n"
            f"Over the OpenStreetMap walking network (pipeline/derived/walk_network.py), from "
            f"the osm_walk_network and osm_walk_barriers snapshots pinned in `inputs.csv`.\n")


def freeze(root, release, say=print, today=None):
    from pipeline import run
    folder = inputs.frozen_dir(root, release)
    if folder.exists():
        raise FreezeError(f"{folder.relative_to(root).as_posix()} exists; a frozen release is "
                          f"never overwritten")
    status = state.status_rows(root, release)
    if not status or status[-1]["state"] != "closed":
        raise FreezeError(f"{release} is {status[-1]['state'] if status else 'no state'}; only "
                          f"a closed release is frozen")
    rc = run.run(root, release, say=say)
    if rc != 0:
        raise FreezeError(f"run {release} exited {rc}; a release is frozen only after exit 0")
    (folder / "tables").mkdir(parents=True)
    (folder / "derived").mkdir()
    for src, sub in ((run.processed_dir(root, release), "tables"),
                     (run.derived_dir(root, release), "derived")):
        for f in sorted(src.glob("*.csv")):
            shutil.copy2(f, folder / sub / f.name)
    shutil.copy2(run.interim_dir(root, release) / "derived_inputs.csv", folder / "inputs.csv")
    (folder / "NOTES.md").write_text(notes_text(root, release, today), encoding="utf-8")
    say(f"froze {release} in {folder.relative_to(root).as_posix()}")
    return 0
