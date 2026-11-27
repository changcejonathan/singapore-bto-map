"""Policy values for a release, looked up through data/curated/policy_mapping.csv.

A release uses the policy version its mapping row names, and only once that row is
confirmed (checked_on filled by the user). Values come from the built policy tables in
data/processed/policy/ (`python -m pipeline policy`). Nothing here is stored per project:
MOP, for example, is project classification -> the release's classification_rules version
-> mop_years (CLAUDE.md design rule 5).

Every function raises PolicyLookupError with the reason when a value can't be looked up, so the
caller can report the slot as missing rather than guess.
"""
from pathlib import Path

from pipeline.sources import read_csv


class PolicyLookupError(Exception):
    pass


def _read(path):
    path = Path(path)
    if not path.exists():
        return None
    return read_csv(path)[1]


def mapping_row(root, release, domain):
    rows = _read(root / "data" / "curated" / "policy_mapping.csv")
    if rows is None:
        raise PolicyLookupError("data/curated/policy_mapping.csv is missing")
    hits = [r for r in rows if r["release"] == release and r["domain"] == domain]
    if len(hits) != 1:
        raise PolicyLookupError(f"policy_mapping has {len(hits)} rows for {release} {domain}")
    return hits[0]


def policy_id(root, release, domain):
    """The confirmed policy_id the release maps `domain` to."""
    row = mapping_row(root, release, domain)
    if not row["policy_id"]:
        raise PolicyLookupError(f"policy_mapping {release} {domain}: no policy_id")
    if not row["checked_on"]:
        raise PolicyLookupError(f"policy_mapping {release} {domain}: not confirmed (checked_on blank)")
    return row["policy_id"]


def policy_rows(root, release, domain):
    """The rows of data/processed/policy/<domain>.csv for the release's mapped version."""
    pid = policy_id(root, release, domain)
    rows = _read(root / "data" / "processed" / "policy" / f"{domain}.csv")
    if rows is None:
        raise PolicyLookupError(f"data/processed/policy/{domain}.csv not built "
                                f"(run python -m pipeline policy)")
    mine = [r for r in rows if r["policy_id"] == pid]
    if not mine:
        raise PolicyLookupError(f"{pid} has no rows in data/processed/policy/{domain}.csv")
    return mine


def classification_rule(root, release, classification):
    """The classification_rules row for a project classification in this release."""
    rows = [r for r in policy_rows(root, release, "classification_rules")
            if r["classification"] == classification]
    if len(rows) != 1:
        raise PolicyLookupError(f"classification_rules for {release}: {len(rows)} rows for "
                                f"{classification!r}")
    return rows[0]


def mop_years(root, release, classification):
    """MOP in years: classification -> mapped classification_rules version -> mop_years."""
    return int(classification_rule(root, release, classification)["mop_years"])
