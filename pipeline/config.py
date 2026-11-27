"""Repo paths, settings, and the source lists (one per release, plus policy, datasets and
reference).

policy is HDB's policy pages, datasets data.gov.sg's datasets. reference (block 7, user
2026-11-24) is pages from any other publisher: each row names its publisher, and its snapshots
go to data/raw/reference/<publisher folder>/.

Every function takes the repo root, so tests can run against a temp folder.
"""
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
RELEASE_ID = re.compile(r"\d{4}-(0[1-9]|1[0-2])")


def load_settings(root):
    with open(root / "config" / "settings.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def releases_dir(root):
    return root / "config" / "releases"


def manifest_path(root):
    return root / "data" / "manifest.csv"


@dataclass(frozen=True)
class SourceList:
    """One sources.csv and where its snapshots go."""
    label: str              # release id, "policy", "datasets" or "reference"
    sources_path: Path
    status_path: Path | None  # releases only
    release: str            # release id, or "" for the other lists
    stages: tuple           # stage values allowed in this list
    raw_root: Path          # every snapshot of this list lives under here
    publisher: str          # "" for reference, whose rows name their own
    row_publisher: bool = False   # reference: a `publisher` column, one raw folder each

    def stage_dir(self, stage):
        """Folder that a stage's snapshots are saved to (not for reference rows)."""
        return self.raw_root / stage if self.release else self.raw_root

    def row_dir(self, row):
        """Folder that a sources row's snapshots are saved to."""
        if self.row_publisher:
            return self.raw_root / publisher_folder(row["publisher"])
        return self.stage_dir(row["stage"])

    def row_publisher_name(self, row):
        """The manifest `publisher` for a sources row's snapshots."""
        return row["publisher"] if self.row_publisher else self.publisher


def publisher_folder(publisher):
    """data/raw/reference/ folder name for a publisher: lower case, every run of other
    characters one '_' ("OpenStreetMap Foundation" -> openstreetmap_foundation)."""
    folder = re.sub(r"[^a-z0-9]+", "_", publisher.lower()).strip("_")
    if not folder:
        raise ValueError(f"publisher {publisher!r} gives no folder name")
    return folder


def source_list(root, target, settings=None):
    """The SourceList for a release id, "policy", "datasets" or "reference"."""
    settings = settings or load_settings(root)
    raw = root / "data" / "raw"
    if target == "reference":
        return SourceList("reference", root / "config" / "reference_sources.csv", None, "",
                          (settings["reference_stage"],), raw / "reference", "",
                          row_publisher=True)
    if target == "policy":
        return SourceList("policy", root / "config" / "policy_sources.csv", None, "",
                          (settings["policy_stage"],), raw / "hdb" / "policy", "HDB")
    if target == "datasets":
        return SourceList("datasets", root / "config" / "dataset_sources.csv", None, "",
                          (settings["dataset_stage"],), raw / "datagovsg", "data.gov.sg")
    if not RELEASE_ID.fullmatch(target):
        raise ValueError(f"not a release id (YYYY-MM), 'policy', 'datasets' or 'reference': "
                         f"{target!r}")
    folder = releases_dir(root) / target
    return SourceList(target, folder / "sources.csv", folder / "status.csv", target,
                      tuple(settings["stages"]), raw / "hdb" / target, "HDB")


def all_targets(root):
    """Every release with a config folder, then policy, datasets and reference."""
    folder = releases_dir(root)
    ids = sorted(p.name for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []
    return ids + ["policy", "datasets", "reference"]
