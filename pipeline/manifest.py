"""data/manifest.csv: one row per file under data/raw/.

Rows are only ever appended. Before any append, every existing row's file and sha256
is verified; on any mismatch nothing is written.
"""
import csv
import hashlib

from pipeline.config import manifest_path

FIELDS = ["path", "sha256", "bytes", "release", "source_name", "publisher", "document",
          "source_url", "retrieved_at", "retrieved_at_basis", "notes"]


class ManifestError(Exception):
    pass


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read(root):
    with open(manifest_path(root), newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ManifestError(f"unexpected manifest columns: {reader.fieldnames}")
        return list(reader)


def verify(root, rows):
    """Raise ManifestError listing every row whose file is missing or changed."""
    errors = []
    for r in rows:
        path = root / r["path"]
        if not path.is_file():
            errors.append(f"missing: {r['path']}")
        elif sha256_file(path) != r["sha256"]:
            errors.append(f"sha256 changed: {r['path']}")
    if errors:
        raise ManifestError("manifest does not match data/raw/, nothing written:\n  "
                            + "\n  ".join(errors))


def append(root, rows):
    with open(manifest_path(root), "a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n").writerows(rows)
