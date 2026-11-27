"""data/processed/site_inputs/: the data.gov.sg-derived files build-site needs, tracked in git
so a fresh clone builds the site without data/raw/ (user, 2026-11-26).

mrt_exits.csv        the MRT station exits of the file the walks read (walk_to_mrt source_ref),
                     MRT only, as walk_to_mrt.load_exits reads them
planning_areas.json  URA 2019 planning areas, reduced as in the PoC (4 decimals, about 11 m),
                     winding checked
dataset_names.csv    each data.gov.sg dataset's name, for the licence notice, from the latest
                     datagovsg_metadata snapshot of its dataset
inputs.csv           file, path, sha256: the raw snapshot(s) each file was derived from

build-site calls update(): each file is derived again when all its raw inputs are present,
and written (with its inputs.csv rows) only if it changed; otherwise the tracked copy is read.
Either way every inputs.csv row must match its manifest row's sha256, and mrt_exits.csv must
come from the exits file the walks read. A raw file whose bytes differ from its manifest row
stops the build.
"""
import csv
import io
import json
from dataclasses import dataclass

from pipeline import manifest
from pipeline.sources import DATAGOVSG_ID, DATAGOVSG_METADATA_ID, read_csv

DIR = "data/processed/site_inputs"
PLANNING_FILE = "data/raw/datagovsg/planning_area_boundary_2019_nosea.geojson"
PLANNING_DECIMALS = 4      # about 11 m (PoC build.py)
EXITS_COLUMNS = ["station_name", "exit_code", "lon", "lat", "source_ref"]
NAMES_COLUMNS = ["source_name", "dataset_id", "dataset_name", "source_ref"]
INPUTS_COLUMNS = ["file", "path", "sha256"]


class SiteInputError(Exception):
    pass


@dataclass
class SiteInputs:
    mrt_exits: list          # rows, lon/lat as floats
    planning_areas: list     # rows {name, source_ref, outline}
    dataset_names: dict      # {source_name: row}


# ---------------------------------------------------------------- serialising

def _csv_text(columns, rows):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return out.getvalue()


def _csv_rows(text):
    return list(csv.DictReader(io.StringIO(text)))


def _exits_rows(text):
    return [{**r, "lon": float(r["lon"]), "lat": float(r["lat"])} for r in _csv_rows(text)]


# ---------------------------------------------------------------- deriving from raw

def _shoelace(ring):
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:]))


def _reduce_ring(ring, exterior):
    pts = []
    for x, y in ring:
        pt = [round(x, PLANNING_DECIMALS), round(y, PLANNING_DECIMALS)]
        if not pts or pt != pts[-1]:
            pts.append(pt)
    if len(pts) < 4:                      # fewer than 3 distinct points plus closure
        return None
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    if (_shoelace(pts) > 0) == exterior:  # planar shoelace > 0: counter-clockwise
        pts.reverse()                     # d3-geo wants exteriors clockwise, holes anticlockwise
    return pts


def derive_exits(root, path):
    """mrt_exits.csv text from the raw exits file `path`."""
    features = json.loads((root / path).read_text(encoding="utf-8"))["features"]
    rows = [{"station_name": f["properties"]["STATION_NA"], "exit_code": f["properties"]["EXIT_CODE"],
             "lon": repr(float(f["geometry"]["coordinates"][0])),
             "lat": repr(float(f["geometry"]["coordinates"][1])), "source_ref": path}
            for f in features if f["properties"]["STATION_NA"].endswith("MRT STATION")]
    if not rows:
        raise SiteInputError(f"{path}: no MRT station exits")
    return _csv_text(EXITS_COLUMNS, rows)


def derive_planning_areas(root):
    """planning_areas.json text from the raw planning areas file."""
    raw = json.loads((root / PLANNING_FILE).read_text(encoding="utf-8"))
    rows = []
    for feat in raw["features"]:
        name = feat["properties"]["PLN_AREA_N"]
        geom = feat["geometry"]
        polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        kept = []
        for poly in polys:
            rings = [_reduce_ring(r, i == 0) for i, r in enumerate(poly)]
            if rings[0] is not None:
                kept.append([r for r in rings if r is not None])
        if not kept:
            raise SiteInputError(f"planning area {name}: nothing left after rounding")
        for poly in kept:                 # build-time winding check (PoC LEARNINGS item 9)
            if _shoelace(poly[0]) > 0 or any(_shoelace(h) < 0 for h in poly[1:]):
                raise SiteInputError(f"planning area {name}: wrong winding after reduction")
        rows.append({"name": name, "source_ref": PLANNING_FILE,
                     "outline": {"type": "MultiPolygon", "coordinates": kept}})
    return json.dumps(rows, ensure_ascii=False, separators=(",", ":")) + "\n"


def metadata_snapshots(root, manifest_rows):
    """{source_name of a datagovsg row: manifest path of the latest metadata snapshot of its
    dataset}, from dataset_sources.csv. A dataset with no metadata snapshot is left out."""
    sources = read_csv(root / "config" / "dataset_sources.csv")[1]
    meta_by_id = {}
    for s in sources:
        m = DATAGOVSG_METADATA_ID.fullmatch(s["url"]) if s["kind"] == "datagovsg_metadata" else None
        if m:
            snaps = [r for r in manifest_rows if r["source_name"] == s["name"]]
            if snaps:
                meta_by_id[m.group(1)] = max(snaps, key=lambda r: r["retrieved_at"])["path"]
    out = {}
    for s in sources:
        m = DATAGOVSG_ID.search(s["url"]) if s["kind"] == "datagovsg" else None
        if m and m.group(1) in meta_by_id:
            out[s["name"]] = (m.group(1), meta_by_id[m.group(1)])
    return out


def derive_dataset_names(root, snaps):
    rows = []
    for name, (dataset_id, path) in sorted(snaps.items()):
        doc = json.loads((root / path).read_text(encoding="utf-8"))
        dataset_name = ((doc.get("data") or {}).get("name") or "").strip()
        if not dataset_name:
            raise SiteInputError(f"{path}: no dataset name")
        rows.append({"source_name": name, "dataset_id": dataset_id,
                     "dataset_name": dataset_name, "source_ref": path})
    return _csv_text(NAMES_COLUMNS, rows)


# ---------------------------------------------------------------- update

def _check_raw(root, path, by_path):
    """The raw file's sha256, which must equal its manifest row's."""
    m = by_path.get(path)
    if m is None:
        raise SiteInputError(f"{path}: no manifest row")
    sha = manifest.sha256_file(root / path)
    if sha != m["sha256"]:
        raise SiteInputError(f"{path}: sha256 differs from its manifest row")
    return sha


def update(root, exits_path, say=print):
    """SiteInputs for the build. exits_path: the exits file the walks read (None when no
    launched or closed release is built: mrt_exits is then empty)."""
    folder = root / DIR
    by_path = {r["path"]: r for r in manifest.read(root)}
    inputs_path = folder / "inputs.csv"
    old_inputs = read_csv(inputs_path)[1] if inputs_path.exists() else []
    new_inputs = {}           # file -> [inputs rows], for files derived again
    texts = {}

    def derive(file, paths, make):
        if paths and all((root / p).exists() for p in paths):
            new_inputs[file] = [{"file": file, "path": p, "sha256": _check_raw(root, p, by_path)}
                                for p in paths]      # checked before anything parses them
            texts[file] = make()
        else:
            tracked = folder / file
            if not tracked.exists():
                missing = [p for p in paths if not (root / p).exists()]
                raise SiteInputError(f"{DIR}/{file} isn't there and its raw input is missing: "
                                     f"{', '.join(missing)}")
            texts[file] = tracked.read_text(encoding="utf-8")

    if exits_path:
        derive("mrt_exits.csv", [exits_path], lambda: derive_exits(root, exits_path))
    derive("planning_areas.json", [PLANNING_FILE], lambda: derive_planning_areas(root))
    snaps = metadata_snapshots(root, list(by_path.values()))
    if not snaps and not (folder / "dataset_names.csv").exists():
        raise SiteInputError("no datagovsg_metadata snapshot and no tracked dataset_names.csv: "
                             "run fetch datasets")
    derive("dataset_names.csv", [p for _, p in snaps.values()],
           lambda: derive_dataset_names(root, snaps))

    inputs = [r for r in old_inputs if r["file"] not in new_inputs]
    inputs += [r for rows in new_inputs.values() for r in rows]
    inputs.sort(key=lambda r: (r["file"], r["path"]))
    changed = []
    for file in new_inputs:
        if not (folder / file).exists() or (folder / file).read_text(encoding="utf-8") != texts[file]:
            changed.append(file)
    inputs_text = _csv_text(INPUTS_COLUMNS, inputs)
    if not inputs_path.exists() or inputs_path.read_text(encoding="utf-8") != inputs_text:
        changed.append("inputs.csv")
        texts["inputs.csv"] = inputs_text
    if changed:
        folder.mkdir(parents=True, exist_ok=True)
        for file in changed:
            with open(folder / file, "w", encoding="utf-8", newline="\n") as f:
                f.write(texts[file])
        say(f"  updated {DIR}/: {', '.join(changed)} (commit them)")

    for r in inputs:              # tracked or derived: each input is the snapshot it names
        m = by_path.get(r["path"])
        if m is None or m["sha256"] != r["sha256"]:
            raise SiteInputError(f"{DIR}/inputs.csv: {r['path']} doesn't match its manifest row")
    for file in texts:
        if file != "inputs.csv" and not any(r["file"] == file for r in inputs):
            raise SiteInputError(f"{DIR}/inputs.csv has no row for {file}")

    exits = []
    if exits_path:
        exits = _exits_rows(texts["mrt_exits.csv"])
        if [r["path"] for r in inputs if r["file"] == "mrt_exits.csv"] != [exits_path]:
            raise SiteInputError(f"{DIR}/mrt_exits.csv wasn't derived from {exits_path}, the "
                                 f"exits file the walks read")
        if not exits:
            raise SiteInputError(f"{DIR}/mrt_exits.csv has no exits")
    names = {r["source_name"]: r for r in _csv_rows(texts["dataset_names.csv"])}
    return SiteInputs(mrt_exits=exits, planning_areas=json.loads(texts["planning_areas.json"]),
                      dataset_names=names)
