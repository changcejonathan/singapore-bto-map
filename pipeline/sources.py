"""sources.csv and status.csv: reading, validation, and new-release."""
import csv
import re
from datetime import date

from pipeline import manifest
from pipeline.config import (
    RELEASE_ID,
    load_settings,
    manifest_path,
    publisher_folder,
    releases_dir,
    source_list,
)

SOURCE_COLUMNS = ["name", "stage", "url", "kind", "repeat", "notes"]
REFERENCE_COLUMNS = SOURCE_COLUMNS + ["publisher"]   # reference_sources.csv
# A manifest row whose notes start "moved from <path>" registers a byte-identical copy of an
# earlier snapshot in its new list's folder; the earlier file and row stay (append-only), and
# the orphan check no longer counts that earlier row against its old list.
MOVED_FROM = re.compile(r"^moved from (data/raw/[^\s;:,]+)")
STATUS_COLUMNS = ["state", "effective_date", "evidence", "note"]
SNAKE = re.compile(r"[a-z][a-z0-9]*(_[a-z0-9]+)*")
DATAGOVSG_ID = re.compile(r"resultId=(d_[0-9a-f]+)")
# kind datagovsg_metadata: the dataset's metadata (its name, for the licence notice), one GET.
DATAGOVSG_METADATA_URL = "https://api-production.data.gov.sg/v2/public/api/datasets/{}/metadata"
DATAGOVSG_METADATA_ID = re.compile(
    r"https://api-production\.data\.gov\.sg/v2/public/api/datasets/(d_[0-9a-f]+)/metadata")


def read_csv(path):
    """(columns, rows) of a CSV, or raise FileNotFoundError."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames or [], list(reader)


def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def columns_for(sl):
    """The columns a SourceList's sources file must have."""
    return REFERENCE_COLUMNS if sl.row_publisher else SOURCE_COLUMNS


def validate_sources(path, stages, kinds, expected=SOURCE_COLUMNS):
    """Every problem in a sources.csv, as 'file line N: ...' strings."""
    try:
        columns, rows = read_csv(path)
    except FileNotFoundError:
        return [f"{path}: missing"]
    if columns != expected:
        return [f"{path}: columns are {columns}, expected {expected}"]
    problems, seen = [], set()
    dataset_ids = {m.group(1) for r in rows if r["kind"] == "datagovsg"
                   for m in [DATAGOVSG_ID.search(r["url"])] if m}
    for line, row in enumerate(rows, start=2):
        where = f"{path} line {line}"
        name = row["name"]
        if not SNAKE.fullmatch(name):
            problems.append(f"{where}: name {name!r} is not snake_case")
        elif name in seen:
            problems.append(f"{where}: duplicate name {name!r}")
        seen.add(name)
        if row["stage"] not in stages:
            problems.append(f"{where}: stage {row['stage']!r} not one of {list(stages)}")
        if row["kind"] not in kinds:
            problems.append(f"{where}: kind {row['kind']!r} not one of {list(kinds)}")
        if row["repeat"] not in ("yes", "no"):
            problems.append(f"{where}: repeat {row['repeat']!r} not 'yes' or 'no'")
        url = row["url"]
        if url and not url.startswith(("http://", "https://")):
            problems.append(f"{where}: url {url!r} is not http(s)")
        if url and row["kind"] == "datagovsg" and not DATAGOVSG_ID.search(url):
            problems.append(f"{where}: datagovsg url has no resultId=d_... dataset id")
        if row["kind"] == "datagovsg_metadata":
            m = DATAGOVSG_METADATA_ID.fullmatch(url)
            if not m:
                problems.append(f"{where}: datagovsg_metadata url is not "
                                f"{DATAGOVSG_METADATA_URL.format('d_...')}")
            elif m.group(1) not in dataset_ids:
                problems.append(f"{where}: datagovsg_metadata for {m.group(1)}, which no "
                                f"datagovsg row in this list has")
        if "publisher" in expected:
            try:
                publisher_folder(row["publisher"])
            except ValueError:
                problems.append(f"{where}: publisher {row['publisher']!r} is empty or gives no "
                                "folder name")
    return problems


def validate_status(path, states, source_names):
    """Every problem in a status.csv: states forward-only (skips allowed), dates ISO and
    never decreasing, evidence naming a sources.csv row."""
    try:
        columns, rows = read_csv(path)
    except FileNotFoundError:
        return [f"{path}: missing"]
    if columns != STATUS_COLUMNS:
        return [f"{path}: columns are {columns}, expected {STATUS_COLUMNS}"]
    problems = []
    last_index, last_date = -1, None
    for line, row in enumerate(rows, start=2):
        where = f"{path} line {line}"
        state = row["state"]
        if state not in states:
            problems.append(f"{where}: state {state!r} not one of {list(states)}")
        else:
            index = states.index(state)
            if index <= last_index:
                problems.append(f"{where}: state {state!r} does not move forward from "
                                f"{states[last_index]!r}")
            last_index = max(last_index, index)
        try:
            when = date.fromisoformat(row["effective_date"])
            if len(row["effective_date"]) != 10:
                raise ValueError
        except ValueError:
            problems.append(f"{where}: effective_date {row['effective_date']!r} is not "
                            "YYYY-MM-DD")
        else:
            if last_date and when < last_date:
                problems.append(f"{where}: effective_date {when} is before {last_date}")
            last_date = max(last_date, when) if last_date else when
        if row["evidence"] not in source_names:
            problems.append(f"{where}: evidence {row['evidence']!r} is not a name in "
                            "sources.csv")
    return problems


def check(root, target, settings=None):
    """All problems for one target (release id, policy or datasets)."""
    settings = settings or load_settings(root)
    sl = source_list(root, target, settings)
    if sl.release and not sl.sources_path.parent.is_dir():
        return [f"{sl.sources_path.parent}: release folder missing"]
    problems = validate_sources(sl.sources_path, sl.stages, settings["kinds"], columns_for(sl))
    if sl.status_path:
        try:
            names = {r["name"] for r in read_csv(sl.sources_path)[1]}
        except (FileNotFoundError, KeyError):
            names = set()
        problems += validate_status(sl.status_path, settings["states"], names)
    return problems + orphan_snapshots(root, sl)


def orphan_snapshots(root, sl):
    """Manifest rows under this list's raw folder whose source_name has no sources row. A row
    that a later row says was moved (notes "moved from <its path>") isn't counted."""
    try:
        names = {r["name"] for r in read_csv(sl.sources_path)[1]}
        rows = manifest.read(root)
    except (FileNotFoundError, KeyError, manifest.ManifestError) as e:
        return [f"{manifest_path(root)}: cannot check snapshots against sources: {e}"]
    moved = {m.group(1) for r in rows if (m := MOVED_FROM.match(r["notes"]))}
    prefix = sl.raw_root.relative_to(root).as_posix() + "/"
    return [f"{manifest_path(root)}: {r['path']} has source_name {r['source_name']!r}, "
            f"which has no row in {sl.sources_path.name}"
            for r in rows if r["path"].startswith(prefix) and r["source_name"] not in names
            and r["path"] not in moved]


def new_release(root, release, settings=None):
    """Create config/releases/<id>/{sources,status}.csv and the raw folders.
    Returns the paths created. Raises FileExistsError if the release exists."""
    if not RELEASE_ID.fullmatch(release):
        raise ValueError(f"release id must be YYYY-MM: {release!r}")
    settings = settings or load_settings(root)
    folder = releases_dir(root) / release
    if folder.exists():
        raise FileExistsError(f"release already exists: {folder}")
    folder.mkdir(parents=True)
    rows = [{**{c: "" for c in SOURCE_COLUMNS}, **r} for r in settings["new_release_rows"]]
    write_csv(folder / "sources.csv", SOURCE_COLUMNS, rows)
    write_csv(folder / "status.csv", STATUS_COLUMNS, [])
    created = [folder / "sources.csv", folder / "status.csv"]
    sl = source_list(root, release, settings)
    for stage in settings["stages"]:
        d = sl.stage_dir(stage)
        if not d.exists():
            d.mkdir(parents=True)
            created.append(d)
    return created
