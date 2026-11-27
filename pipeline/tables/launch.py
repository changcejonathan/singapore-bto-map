"""Launch slots -> the release tables releases, projects, flat_types and
hdb_resale_comparables (docs/schema.md; columns from slots.yaml `tables:`).

Project ID: <release>_<TOWN>_<n>. TOWN is the press release town, upper-cased with spaces
as hyphens; n counts projects within that town in order of first appearance in Annex A's
supply table. (No preview has been captured for any release yet, so every ID is assigned
at launch.)

releases.rates_status (block 4c): `final` or `provisional` from the rate pages read,
`unpublished` when the release's missing_slots.csv logs application_rates, else blank.
projects.subsidy_recovery_status (block 4c): the release's mapped classification_rules
version's subsidy_recovery for the project's classification (`none` or `per_project`),
blank when that mapping isn't confirmed yet. MOP is never stored here: it's looked up
(pipeline/policy/lookup.py).
"""
from datetime import date


class TableError(Exception):
    pass


def town_key(town):
    return town.upper().replace(" ", "-")


def project_ids(release, roster, supply):
    """{project_name: project_id}."""
    town = {r["project_name"]: r["town"] for r in roster}
    order = list(dict.fromkeys(r["project_name"] for r in supply))
    if set(order) != set(town):
        raise TableError(f"supply projects {order} != roster {sorted(town)}")
    ids, seq = {}, {}
    for name in order:
        key = town_key(town[name])
        seq[key] = seq.get(key, 0) + 1
        ids[name] = f"{release}_{key}_{seq[key]}"
    return ids


def ref(row):
    return f"{row['source_file']} {row['source_ref']}"


def releases(release, status_rows, roster, rates_status=""):
    launched = [r for r in status_rows if r["state"] == "launched"]
    if len(launched) != 1:
        raise TableError(f"status.csv has {len(launched)} 'launched' rows")
    launch_date = launched[0]["effective_date"]
    totals = {r["release_total_units"] for r in roster}
    if len(totals) != 1:
        raise TableError(f"release_total_units differs between roster rows: {totals}")
    return [{"release": release, "label": date.fromisoformat(launch_date).strftime("%B %Y"),
             "state": status_rows[-1]["state"], "launch_date": launch_date,
             "release_total_units": totals.pop(), "rates_status": rates_status}]


def projects(release, ids, roster, subsidy, recovery=None, recovery_ref=""):
    pct = {r["project_name"]: r for r in subsidy}
    out = []
    for r in sorted(roster, key=lambda r: list(ids).index(r["project_name"])):
        s = pct.get(r["project_name"])
        refs = [ref(r)] + ([ref(s)] if s else []) + ([recovery_ref] if recovery else [])
        out.append({"project_id": ids[r["project_name"]], "release": release, "town": r["town"],
                    "project_name": r["project_name"], "classification": r["classification"],
                    "subsidy_recovery_status": (recovery or {}).get(r["classification"], ""),
                    "subsidy_recovery_pct": s["subsidy_recovery_pct"] if s else "",
                    "name_markers": r["name_markers"], "source_ref": "; ".join(refs)})
    return out


def with_ids(ids, rows, columns):
    return [{**{c: r[c] for c in columns if c in r}, "project_id": ids[r["project_name"]],
             "source_ref": ref(r)} for r in rows]


def build(release, status_rows, interim, tables, rates_status="", recovery=None, recovery_ref=""):
    """{table name: rows} for the four launch tables. `recovery` maps classification to
    classification_rules.subsidy_recovery for the release's mapped version."""
    roster, supply = interim["project_roster"], interim["supply_pricing"]
    ids = project_ids(release, roster, supply)
    out = {
        "releases": releases(release, status_rows, roster, rates_status),
        "projects": projects(release, ids, roster, interim["subsidy_recovery"], recovery,
                             recovery_ref),
        "flat_types": with_ids(ids, supply, tables["flat_types"]["columns"]),
        "hdb_resale_comparables": with_ids(ids, interim["hdb_resale_comparables"],
                                           tables["hdb_resale_comparables"]["columns"]),
    }
    for name, rows in out.items():
        columns = tables[name]["columns"]
        out[name] = [{c: r.get(c, "") for c in columns} for r in rows]
        extra = {k for r in rows for k in r} - set(columns)
        if extra:
            raise TableError(f"{name}: fields not in slots.yaml tables: {sorted(extra)}")
    return out


def application_rates(interim_rows, columns):
    """The application_rates table: the kept snapshots' records (D4), source_ref with the file."""
    return [{**{c: r[c] for c in columns if c in r and c != "source_ref"}, "source_ref": ref(r)}
            for r in interim_rows]
