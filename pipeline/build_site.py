"""python -m pipeline build-site: the static JSON the page reads, driven by config/panel_facts.csv.

Which releases: the toggle set (settings.yaml `toggle`), meaning the release in preview (if
include_preview) plus the `launched_count` most recent launched or closed releases, by the
`launched` date in status.csv. A release is built only when its last `run` passed every check
(data/interim/<release>/checks.csv) and its required-slot check has no `missing` slot
(required_slots.csv). The others are listed and the command exits 2.

What goes in: only the fields panel_facts.csv registers for the release's state, plus each
row's key columns. Nothing is combined or computed here (design rule 1). Every registered
field must be present in the output (coverage()), or the build fails (exit 1). A blank source
value is null, never 0.

web/data/releases.json        the toggle: one entry per built release, the attributions and
                              the outside links (site_links)
web/data/<release>.json       launched or closed: {release, releases, projects[],
                              application_rates[], rate_pools[], reference{}}
                              preview: {release, releases, preview[]}
  projects[]: {project_id, <table>: {field: value}} for one-row-per-project tables
              (projects, site_locations, site_outlines, walk_to_mrt, walk_routes,
              classification_rules) and {<table>: [rows]} for flat_types, resale_levels and
              hdb_resale_comparables
  reference:  {income_ceilings | grant_tiers: {policy_id, rows[], policy_registry{},
              policy_mapping{}}} via the policy mapping
web/data/mrt_exits.json       site-wide: the MRT exits file every walk_to_mrt row read
web/data/planning_areas.json  site-wide: URA 2019 planning areas, reduced as in the PoC
                              (both, and the data.gov.sg dataset names, come from the tracked
                              data/processed/site_inputs/: pipeline/site_inputs.py)
web/data/wording.json         site-wide: {fact_id: {label, wording}} from panel_facts.csv, the
                              only wording the page shows

Site tables (slots.yaml group `site`, block 6) are assembled here from checked inputs only:
walk_routes splits run's walk route (data/interim/<release>/walk_to_mrt_detail.csv) into its
straight start leg, its route over the OSM walking network and its straight end leg, and fails
unless the route starts at the site point and ends at the stated exit; rate_pools resolves run's checked project_names
to project_ids and maps the row's printed flat type through the units_match_supply pools.
MEDIAN rate rows are never written (plan, Decisions > Front end).

Rates (site_rates, user 2026-11-29): only the rows the panel shows are written, a closed
release's final rows or a launched release's newest as-at date; earlier snapshots stay in the
processed and frozen tables. rates_gaps checks the result (one as-at date; closed: every row
final; launched: none); rates logged as unpublished stop the build. Numbers are converted by
their column's declared type (catalogue.column_types), never by a fact's display format;
resale_reason_gaps checks no resale row with a blank_reason carries figures.
"""
import json
import re

from pipeline import catalogue, site_inputs, state
from pipeline.config import load_settings, releases_dir
from pipeline.policy import lookup
from pipeline.sources import read_csv

PER_PROJECT = ["projects", "site_locations", "site_outlines", "walk_to_mrt", "walk_routes",
               "classification_rules"]
PROJECT_LISTS = ["flat_types", "resale_levels", "hdb_resale_comparables"]
RELEASE_LISTS = ["application_rates", "rate_pools", "preview", "dataset_credits"]
REFERENCE = ["income_ceilings", "grant_tiers"]
REFERENCE_META = ["policy_registry", "policy_mapping"]   # placed inside each reference entry
SITE_WIDE = {"mrt_exits": "mrt_exits.json", "planning_areas": "planning_areas.json",
             "site_links": "releases.json"}
NUMERIC = {"int", "sgd", "sgd_range", "percent", "years", "minutes", "ratio", "point"}
INT = re.compile(r"-?\d+")
DEC = re.compile(r"-?\d+\.\d+")
RELEASE_FILE = re.compile(r"\d{4}-\d{2}\.json")
LINK_SOURCE_LISTS = ("policy_sources.csv", "reference_sources.csv")   # web.links rows
POINT_TOLERANCE = 1e-6    # degrees: route ends must equal the site point and the exit
ATTRIBUTION = [
    "HDB press releases, annexes and rate pages (data/raw/hdb/<release>/)",
    "data.gov.sg: HDB resale prices, MRT station exits, URA Master Plan 2019 planning area boundaries",
    "OneMap (Singapore Land Authority): street map tiles, loaded live by the page; none stored",
    "Site outlines, site points and walking routes (c) OpenStreetMap contributors, ODbL",
]


class BuildError(Exception):
    pass


def facts_for(facts, st):
    """{table: [fields]} registered for state `st`, in panel_facts order."""
    out = {}
    for f in facts:
        if st in catalogue._split(f["states"]):
            for field in catalogue._split(f["source_field"]):
                out.setdefault(f["source_table"], [])
                if field not in out[f["source_table"]]:
                    out[f["source_table"]].append(field)
    return out


class Formats(dict):
    """{(table, field): display format} from panel_facts.csv, carrying the declared column
    types (catalogue.column_types) that values are converted by."""
    types = {}


def formats(facts, cat=None):
    """{(table, field): format}, with `.types` the declared column types (panel gap G1,
    2026-11-29: a number is converted by its column's declared type in slots.yaml, never by
    the display format of whichever fact names the field last)."""
    out = Formats({(f["source_table"], fld): f["format"] for f in facts
                   for fld in catalogue._split(f["source_field"])})
    out.types = catalogue.column_types(cat) if cat is not None else {}
    return out


def format_type_gaps(facts, types):
    """['fact_id: table.field (type)', ...] for each fact of one field whose display format is
    numeric but whose column is not declared int or decimal: the page would get text where it
    formats a number. (A fact of several fields may mix a label field with figures, e.g.
    walk_map_label or grant_tiers, so only single-field facts are held to this.)"""
    gaps = []
    for f in facts:
        fields = catalogue._split(f["source_field"])
        if f["format"] in NUMERIC and len(fields) == 1:
            t = types.get((f["source_table"], fields[0]))
            if t not in catalogue.NUMERIC_TYPES:
                gaps.append(f"{f['fact_id']}: {f['source_table']}.{fields[0]} ({t or 'no type'})")
    return gaps


def value(v, fmt, typ=None, where=""):
    """A site value: blank -> null; true/false -> bool; a polygon or line fact's JSON parsed;
    an int or decimal column converted by its declared type, failing on a value that isn't
    one; anything else text, as stored."""
    if v is None or v == "":
        return None
    if not isinstance(v, str):
        return v
    if v in ("true", "false"):
        return v == "true"
    if fmt in ("polygon", "line") and v[:1] in "{[":   # a fact's name field stays text
        return json.loads(v)
    if typ == "int":
        if not INT.fullmatch(v):
            raise BuildError(f"{where}: {v!r} is declared int in slots.yaml but isn't a whole number")
        return int(v)
    if typ == "decimal":
        if not (INT.fullmatch(v) or DEC.fullmatch(v)):
            raise BuildError(f"{where}: {v!r} is declared decimal in slots.yaml but isn't a number")
        return float(v) if DEC.fullmatch(v) else int(v)
    return v


def pick(row, table, fields, keys, fmts):
    types = getattr(fmts, "types", {})
    return {f: value(row.get(f, ""), fmts.get((table, f)), types.get((table, f)), f"{table}.{f}")
            for f in keys + fields}


def toggle_releases(root, settings):
    """[(release, state, launch_date)] in the toggle, newest first."""
    rows = []
    for folder in sorted(p for p in releases_dir(root).iterdir() if p.is_dir()):
        status = state.status_rows(root, folder.name)
        if not status:
            continue
        launched = next((r["effective_date"] for r in status if r["state"] == "launched"), "")
        rows.append((folder.name, status[-1]["state"], launched))
    cfg = settings["toggle"]
    launched = sorted((r for r in rows if r[1] in ("launched", "closed")),
                      key=lambda r: r[2], reverse=True)[:cfg["launched_count"]]
    preview = [r for r in rows if r[1] == "preview"] if cfg["include_preview"] else []
    return preview + launched


def readiness(root, release):
    """None when the release may be built, else the reason it isn't."""
    folder = root / "data" / "interim" / release
    req, chk = folder / "required_slots.csv", folder / "checks.csv"
    if not req.exists() or not chk.exists():
        return "not run yet"
    failed = [r for r in read_csv(chk)[1] if r["ok"] != "pass"]
    if failed:
        return f"{len(failed)} check(s) failed in the last run"
    missing = [r["slot"] for r in read_csv(req)[1] if r["status"] == "missing"]
    if missing:
        return f"required slots missing: {missing}"
    return None


def _table(root, release, name, group):
    base = {"release": root / "data" / "processed" / release,
            "derived": root / "data" / "processed" / "derived" / release,
            "interim": root / "data" / "interim" / release}[group]
    path = base / f"{name}.csv"
    if not path.exists():
        raise BuildError(f"{release}: {path.relative_to(root).as_posix()} missing")
    return read_csv(path)[1]


def _same_point(a, b):
    return abs(a[0] - b[0]) <= POINT_TOLERANCE and abs(a[1] - b[1]) <= POINT_TOLERANCE


# ---------------------------------------------------------------- site tables

def exits_file(walk_rows):
    """The one MRT exits file the walk_to_mrt rows read (first part of their source_ref)."""
    files = {r["source_ref"].split(";")[0].strip() for r in walk_rows}
    if len(files) != 1:
        raise BuildError(f"walk_to_mrt rows read {len(files)} MRT exits files: {sorted(files)}")
    return files.pop()


def walk_route_rows(root, release, walk, sites, exits):
    """{project_id: walk_routes row} from run's walk detail. Fails unless each route starts at
    the project's site point and ends at the exit its walk_to_mrt row names."""
    detail = {r["project_id"]: r for r in _table(root, release, "walk_to_mrt_detail", "interim")}
    where = {(e["station_name"], e["exit_code"]): (e["lon"], e["lat"]) for e in exits}
    out = {}
    for pid, w in walk.items():
        d = detail.get(pid)
        if d is None:
            raise BuildError(f"{pid}: no walk_to_mrt_detail row")
        if (d["station_name"], d["exit_code"], d["walk_metres"]) != (
                w["station_name"], w["exit_code"], w["walk_metres"]):
            raise BuildError(f"{pid}: walk_to_mrt_detail doesn't match walk_to_mrt")
        coords = json.loads(d["route"])
        if len(coords) < 3:
            raise BuildError(f"{pid}: walk route has {len(coords)} points, expected at least 3 "
                             f"(site point, network route of 1+, exit)")
        site = sites.get(pid)
        if site is None or not _same_point(coords[0], (float(site["lon"]), float(site["lat"]))):
            raise BuildError(f"{pid}: walk route doesn't start at the site point")
        ex = where.get((w["station_name"], w["exit_code"]))
        if ex is None or not _same_point(coords[-1], ex):
            raise BuildError(f"{pid}: walk route doesn't end at {w['station_name']} {w['exit_code']}")
        line = lambda c: json.dumps({"type": "LineString", "coordinates": c}, separators=(",", ":"))
        # A walk whose start and exit snap to the same network point has a network part of one
        # point (OSM walks, e.g. Bayshore Sails 2026-11); it is written as a zero-length line.
        network = coords[1:-1] if len(coords) > 3 else [coords[1], coords[1]]
        out[pid] = {"project_id": pid, "start_leg": line(coords[:2]),
                    "network_route": line(network), "end_leg": line(coords[-2:]),
                    "source_ref": w["source_ref"]}
    return out


def rate_pool_rows(root, release, rates, names, pools):
    """rate_pools rows, one per application_rates table row (MEDIAN rows excluded)."""
    interim = _table(root, release, "application_rates", "interim")
    key = lambda r: (r["as_at"], r["section"], r["town"], r["flat_type_printed"])
    printed = {}
    for r in interim:
        if r["is_median"] == "true":
            continue
        printed.setdefault(key(r), set()).add(r["project_names"])
    out, seen = [], set()
    for r in rates:
        k = key(r)
        if r["is_median"] == "true" or k in seen:
            continue
        seen.add(k)
        found = printed.get(k)
        if not found or len(found) != 1:
            raise BuildError(f"{release} {k}: {len(found or [])} project_names in the interim "
                             f"application_rates, expected 1")
        pnames = [n for n in found.pop().split("; ") if n]
        unknown = [n for n in pnames if n not in names]
        if unknown or not pnames:
            raise BuildError(f"{release} {k}: projects not in the roster: {unknown or 'none named'}")
        types = pools.get(r["flat_type_printed"] or r["section"])
        if types is None:
            raise BuildError(f"{release} {k}: no units_match_supply pool")
        out.append({"release": release, "as_at": r["as_at"], "section": r["section"],
                    "town": r["town"], "flat_type_printed": r["flat_type_printed"],
                    "project_ids": [names[n] for n in pnames], "flat_types": list(types)})
    return out


def site_rates(release, st, rates_status, rows):
    """The application_rates rows the panel shows (panel gap G3, user 2026-11-29): a closed
    release's final rows, a launched release's newest as-at date. Earlier snapshots stay in the
    processed and frozen tables; they leave the site data only. MEDIAN rows are never written.
    Rates logged as unpublished stop the build: no release has had them, so how the page shows
    that case is decided when it first happens."""
    if rates_status == "unpublished":
        raise BuildError(f"{release}: application rates are logged as unpublished "
                         f"(missing_slots.csv). The site build has no rule for this case yet: "
                         f"decide how the panel shows it before building")
    rows = [r for r in rows if r["is_median"] != "true"]
    if not rows:
        return []
    if st == "closed":
        final = [r for r in rows if r["final"] == "true"]
        if not final:
            raise BuildError(f"{release}: closed, but no final application rates were read "
                             f"(rates_status {rates_status or 'blank'})")
        return final
    newest = max(r["as_at"] for r in rows)
    return [r for r in rows if r["as_at"] == newest]


def rates_gaps(doc, st):
    """Problems with the rates in a release's site data: it must hold exactly one as-at date
    (a launched release may have none yet: rates aren't required at launched); closed means
    every row is final, launched means no row is."""
    rows = doc.get("application_rates") or []
    dates = sorted({r["as_at"] for r in rows})
    problems = []
    if len(dates) != 1 and not (st == "launched" and not dates):
        problems.append(f"{len(dates)} as-at dates for rates, expected 1: {dates}")
    if st == "closed" and any(r.get("final") is not True for r in rows):
        problems.append("closed, but not every rates row is final")
    if st == "launched" and any(r.get("final") is True for r in rows):
        problems.append("launched, but a rates row is final")
    pool_dates = sorted({r["as_at"] for r in doc.get("rate_pools") or []})
    if pool_dates != dates:
        problems.append(f"rate_pools as-at dates {pool_dates} differ from the rates' {dates}")
    return problems


RESALE_FIGURES = ("n", "median", "q1", "q3", "min", "max", "comparable_min", "comparable_max",
                  "ref_n", "ref_median", "ref_median_lease_years")


def resale_reason_gaps(doc):
    """['project_id flat_type: ...'] for each resale_levels row with a blank_reason that also
    carries figures (panel gap G2, user 2026-11-29): the panel shows only the reason, so a
    reason must never hide figures. Tier none with comparable_k 0, or (CCA rows, which have no
    resale flat type) tier and comparable_k blank; every level figure blank."""
    gaps = []
    for p in doc.get("projects", []):
        for r in p.get("resale_levels") or []:
            if r.get("blank_reason") in (None, ""):
                continue
            where = f"{p['project_id']} {r.get('flat_type')}"
            if r.get("tier") not in ("none", None):
                gaps.append(f"{where}: tier {r.get('tier')!r}, expected none")
            if r.get("comparable_k") not in (0, None):
                gaps.append(f"{where}: comparable_k {r.get('comparable_k')!r}, expected 0")
            shown = [f for f in RESALE_FIGURES if r.get(f) is not None]
            if shown:
                gaps.append(f"{where}: figures {shown} would be hidden by the reason")
    return gaps


def rate_pools_config(cat):
    for rule in cat.slots["application_rates"]["validation"]:
        if rule.get("rule") == "units_match_supply":
            return rule["pools"]
    raise BuildError("slots.yaml application_rates has no units_match_supply rule")


def site_link_rows(root, settings):
    """site_links rows from settings.yaml web.links; each must be a policy_sources.csv or
    reference_sources.csv row with a snapshot."""
    sources = {}
    for name in LINK_SOURCE_LISTS:
        path = root / "config" / name
        if path.exists():
            sources.update({r["name"]: r for r in read_csv(path)[1]})
    manifest = read_csv(root / "data" / "manifest.csv")[1]
    rows = []
    for link in (settings.get("web") or {}).get("links") or []:
        src = sources.get(link["source_name"])
        if src is None or src["url"] != link["url"]:
            raise BuildError(f"web.links {link['link_id']}: not a {' or '.join(LINK_SOURCE_LISTS)} "
                             f"row with that url")
        if not any(m.get("source_name") == link["source_name"] and m.get("source_url") == link["url"]
                   for m in manifest):
            raise BuildError(f"web.links {link['link_id']}: no snapshot in data/manifest.csv")
        rows.append({k: link[k] for k in ("link_id", "url", "source_name")})
    return rows


def dataset_credit_rows(root, release, settings, dataset_names):
    """dataset_credits rows: the release's data.gov.sg inputs (derived_inputs.csv) and the
    planning areas file, each with data.gov.sg's dataset name (site_inputs dataset_names.csv,
    from a metadata snapshot) and the data snapshot's access date."""
    licence = (settings.get("web") or {}).get("open_data_licence_url")
    if not licence:
        raise BuildError("settings.yaml web.open_data_licence_url missing")
    sources = {r["name"]: r for r in read_csv(root / "config" / "dataset_sources.csv")[1]
               if r["kind"] == "datagovsg"}
    manifest = {m["path"]: m for m in read_csv(root / "data" / "manifest.csv")[1]}
    used = {r["input"]: r["path"] for r in _table(root, release, "derived_inputs", "interim")
            if r["input"] in sources}
    used["planning_area_boundary_2019_nosea"] = site_inputs.PLANNING_FILE
    rows = []
    for name, path in sorted(used.items()):
        m = manifest.get(path)
        if m is None or not m["retrieved_at"]:
            raise BuildError(f"{release}: {path} has no manifest row with retrieved_at")
        named = dataset_names.get(name)
        if named is None:
            raise BuildError(f"{name}: no dataset name in {site_inputs.DIR}/dataset_names.csv "
                             f"(fetch datasets saves its metadata)")
        rows.append({"source_name": name, "dataset_name": named["dataset_name"],
                     "accessed_on": m["retrieved_at"][:10], "source": "data.gov.sg",
                     "licence_url": licence})
    return rows


def check_income_ceiling_basis(registry_row):
    """The page labels the income-ceiling table "for families" because every version so far
    equals a row of HDB's Table A1 (Families), as policy_registry notes record. A version whose
    notes don't say so stops the build: the label would need checking."""
    if "Table A1" not in registry_row.get("notes", ""):
        raise BuildError(f"{registry_row['policy_id']}: registry notes don't tie it to Table A1 "
                         f"(Families); the page's household-type label needs checking")


# ---------------------------------------------------------------- release JSON

def preview_json(root, release, cat):
    want = facts_for(cat.panel_facts, "preview")
    fmts = formats(cat.panel_facts, cat)
    rows = _table(root, release, "preview", "release")
    keys = [k for k in cat.tables["preview"]["key"] if k != "release"]
    return {"release": release,
            "releases": pick({"release": release}, "releases", want.get("releases", []),
                             ["release"], fmts),
            "preview": [pick(r, "preview", want["preview"], keys, fmts) for r in rows]}


def release_json(root, release, st, cat, inputs):
    """The release's JSON. `inputs`: the site_inputs.SiteInputs of the build."""
    if st == "preview":
        return preview_json(root, release, cat)
    want = facts_for(cat.panel_facts, st)
    fmts = formats(cat.panel_facts, cat)
    tables = cat.tables
    keys = lambda t, drop=("project_id", "release"): [k for k in tables[t]["key"] if k not in drop]

    releases = _table(root, release, "releases", "release")
    projects = _table(root, release, "projects", "release")
    names = {p["project_name"]: p["project_id"] for p in projects}
    walk_rows = _table(root, release, "walk_to_mrt", "derived")
    rows = {
        "projects": {p["project_id"]: p for p in projects},
        "site_locations": {names[r["project_name"]]: r for r in read_csv(
            root / "data" / "curated" / "site_locations.csv")[1]
            if r["release"] == release and r["project_name"] in names},
        "site_outlines": {r["project_id"]: r for r in _table(root, release, "site_outlines", "derived")},
        "walk_to_mrt": {r["project_id"]: r for r in walk_rows},
    }
    if "walk_routes" in want:
        rows["walk_routes"] = walk_route_rows(root, release, rows["walk_to_mrt"],
                                              rows["site_locations"], inputs.mrt_exits)
    lists = {"flat_types": _table(root, release, "flat_types", "release"),
             "resale_levels": _table(root, release, "resale_levels", "derived"),
             "hdb_resale_comparables": _table(root, release, "hdb_resale_comparables", "release")}

    out_projects = []
    for p in projects:
        pid = p["project_id"]
        rec = {"project_id": pid}
        for t in PER_PROJECT:
            if t not in want:
                continue
            if t == "classification_rules":
                try:
                    r = lookup.classification_rule(root, release, p["classification"])
                except lookup.PolicyLookupError as e:
                    raise BuildError(f"{pid}: {e}")
                rec[t] = {"policy_id": r["policy_id"], **pick(r, t, want[t], [], fmts)}
                continue
            if pid not in rows[t]:
                raise BuildError(f"{pid}: no {t} row")
            rec[t] = pick(rows[t][pid], t, want[t], [], fmts)
        for t in PROJECT_LISTS:
            if t in want:
                rec[t] = [pick(r, t, want[t], keys(t), fmts) for r in lists[t]
                          if r["project_id"] == pid]
        out_projects.append(rec)

    out = {"release": release,
           "releases": pick(releases[0], "releases", want.get("releases", []), ["release"], fmts),
           "projects": out_projects}
    path = root / "data" / "processed" / release / "application_rates.csv"
    rates = site_rates(release, st, releases[0]["rates_status"],
                       read_csv(path)[1] if path.exists() else [])
    if "application_rates" in want:
        out["application_rates"] = [pick(r, "application_rates", want["application_rates"],
                                         keys("application_rates", ("release",)), fmts)
                                    for r in rates]
    if "dataset_credits" in want:
        out["dataset_credits"] = [pick(r, "dataset_credits", want["dataset_credits"], [], fmts)
                                  for r in dataset_credit_rows(root, release, cat.settings,
                                                               inputs.dataset_names)]
    if "rate_pools" in want:
        pools = rate_pool_rows(root, release, rates, names, rate_pools_config(cat)) if rates else []
        out["rate_pools"] = [pick(r, "rate_pools", want["rate_pools"],
                                  keys("rate_pools", ("release",)), fmts) for r in pools]
    out["reference"] = {}
    registry_path = root / "data" / "processed" / "policy" / "policy_registry.csv"
    registry = {r["policy_id"]: r for r in read_csv(registry_path)[1]} if registry_path.exists() else {}
    for t in REFERENCE:
        if t in want:
            try:
                pid, prow = lookup.policy_id(root, release, t), lookup.policy_rows(root, release, t)
                mapping = lookup.mapping_row(root, release, t)
            except lookup.PolicyLookupError as e:
                raise BuildError(f"{release}: {t}: {e}")
            entry = {"policy_id": pid, "rows": [
                pick(r, t, want[t], keys(t, ("policy_id",)), fmts) for r in prow]}
            if "policy_registry" in want:
                if pid not in registry:
                    raise BuildError(f"{release}: {pid} not in data/processed/policy/policy_registry.csv")
                if t == "income_ceilings":
                    check_income_ceiling_basis(registry[pid])
                entry["policy_registry"] = pick(registry[pid], "policy_registry",
                                                want["policy_registry"], [], fmts)
            if "policy_mapping" in want:
                entry["policy_mapping"] = pick(mapping, "policy_mapping", want["policy_mapping"], [], fmts)
            out["reference"][t] = entry
    return out


def coverage(doc, facts, st):
    """['fact_id: where' ...] for every registered fact field missing from a release JSON.
    Site-wide tables and ui_text rows are checked by site_coverage()."""
    missing = []
    for f in facts:
        if st not in catalogue._split(f["states"]):
            continue
        t = f["source_table"]
        if f["format"] == catalogue.UI_TEXT or t in SITE_WIDE:
            continue
        for field in catalogue._split(f["source_field"]):
            where = f"{f['fact_id']}: {t}.{field}"
            if t == "releases":
                if field not in doc.get("releases", {}):
                    missing.append(where)
            elif t in PER_PROJECT or t in PROJECT_LISTS:
                if not doc.get("projects"):
                    missing.append(f"{where} (no projects)")
                for p in doc.get("projects", []):
                    v = p.get(t)
                    rows = v if isinstance(v, list) else [v]
                    if v is None or any(not isinstance(r, dict) or field not in r for r in rows):
                        missing.append(f"{where} ({p.get('project_id')})")
                        break
            elif t in RELEASE_LISTS:
                if t not in doc or any(field not in r for r in doc[t]):
                    missing.append(where)
            elif t in REFERENCE:
                ref = doc.get("reference", {}).get(t)
                if ref is None or not ref["rows"] or any(field not in r for r in ref["rows"]):
                    missing.append(where)
            elif t in REFERENCE_META:
                refs = doc.get("reference", {})
                if not refs or any(field not in (r.get(t) or {}) for r in refs.values()):
                    missing.append(where)
            else:
                missing.append(f"{where} (table not placed by build_site)")
    return missing


def site_coverage(site_docs, facts):
    """Missing registered fields in the site-wide files, and ui_text rows missing from wording."""
    missing = []
    for f in facts:
        if f["format"] == catalogue.UI_TEXT:
            if f["fact_id"] not in site_docs["wording"]:
                missing.append(f"{f['fact_id']}: wording.json")
            continue
        t = f["source_table"]
        if t not in SITE_WIDE:
            continue
        if t == "mrt_exits" and not site_docs.get("launched_built"):
            continue                    # no launched or closed release built: no walk read exits
        rows = site_docs[t]
        for field in catalogue._split(f["source_field"]):
            if not rows or any(field not in r for r in rows):
                missing.append(f"{f['fact_id']}: {SITE_WIDE[t]} {t}.{field}")
    return missing


# Value-keyed wording: the page looks these facts' wording up by a data value
# (web/panel.js `say(id, vars, value)`), held in the named field. A value with no wording row
# stops the build here, before the browser smoke test (user, 2026-11-09).
VALUE_WORDING = {"subsidy_recovery": "subsidy_recovery_status",
                 "walk_mrt_start": "start_point_basis",
                 "grant_scheme_heading": "scheme"}


def _field_values(obj, field):
    """Every non-blank value of `field` anywhere in a JSON document."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == field and v not in (None, ""):
                yield v
            else:
                yield from _field_values(v, field)
    elif isinstance(obj, list):
        for v in obj:
            yield from _field_values(v, field)


def wording_gaps(doc, wording):
    """['fact_id: value', ...] for each data value in `doc` that its value-keyed wording has no
    row for."""
    gaps = []
    for fact_id, field in VALUE_WORDING.items():
        w = (wording.get(fact_id) or {}).get("wording")
        rows = w if isinstance(w, dict) else {}
        gaps += [f"{fact_id}: {v}" for v in sorted(set(_field_values(doc, field)) - set(rows))]
    return gaps


def wording_json(facts):
    """{fact_id: {label, wording}}: the only text the page shows. wording is a template string,
    a {value: text} map, or null (the page shows the label)."""
    out = {}
    for f in facts:
        w = f["wording"].strip()
        out[f["fact_id"]] = {"label": f["panel_label"],
                             "wording": catalogue.wording_parts(w) if w else None}
    return out


def site_docs_for(root, cat, settings, inputs):
    """The site-wide tables, picked to their registered fields."""
    fmts = formats(cat.panel_facts, cat)
    fields = {}
    for f in cat.panel_facts:
        if f["source_table"] in SITE_WIDE:
            fields.setdefault(f["source_table"], [])
            fields[f["source_table"]] += [x for x in catalogue._split(f["source_field"])
                                          if x not in fields[f["source_table"]]]
    raw = {"mrt_exits": inputs.mrt_exits, "planning_areas": inputs.planning_areas,
           "site_links": site_link_rows(root, settings)}
    docs = {t: [pick(r, t, fields.get(t, []), [], fmts) for r in rows] for t, rows in raw.items()}
    docs["wording"] = wording_json(cat.panel_facts)
    return docs


def unapproved_wording(panel_facts):
    """fact_ids whose panel_facts.csv approval is 'not approved' (catalogue.load has already
    checked every approval is either that or 'approved <by whom, when>')."""
    return [f["fact_id"] for f in panel_facts if f["approval"].strip() == "not approved"]


def build(root, say=print, smoke=True, publish=False, live_tiles=True):
    """publish=True (build-site --publish, user 2026-11-24): refuse to build, writing nothing,
    while any panel_facts.csv row is unapproved. A plain build only notes them.
    live_tiles=False (--no-live-tiles, CI): the smoke test blocks OneMap and skips its
    live-tile checks."""
    cat = catalogue.load(root)
    unapproved = unapproved_wording(cat.panel_facts)
    if publish and unapproved:
        raise BuildError(f"--publish: {len(unapproved)} panel_facts rows not approved; nothing "
                         f"written: {', '.join(unapproved)}")
    gaps = format_type_gaps(cat.panel_facts, catalogue.column_types(cat))
    if gaps:
        raise BuildError(f"panel facts with a numeric format whose column slots.yaml doesn't "
                         f"declare int or decimal: {gaps}")
    settings = load_settings(root)
    built, skipped, docs = [], [], {}
    toggle = toggle_releases(root, settings)
    ready = []
    for release, st, launch in toggle:
        reason = readiness(root, release)
        if reason:
            skipped.append((release, reason))
        else:
            ready.append((release, st, launch))
    walk_rows = [r for release, st, _ in ready if st != "preview"
                 for r in _table(root, release, "walk_to_mrt", "derived")]
    try:
        inputs = site_inputs.update(root, exits_file(walk_rows) if walk_rows else None, say=say)
    except site_inputs.SiteInputError as e:
        raise BuildError(str(e))
    site = site_docs_for(root, cat, settings, inputs)
    for release, st, launch in ready:
        doc = release_json(root, release, st, cat, inputs)
        missing = coverage(doc, cat.panel_facts, st)
        if missing:
            raise BuildError(f"{release}: registered facts missing from the output: {missing}")
        gaps = wording_gaps(doc, site["wording"])
        if gaps:
            raise BuildError(f"{release}: data values with no wording row in panel_facts.csv: "
                             f"{gaps}")
        if st != "preview":
            gaps = rates_gaps(doc, st)
            if gaps:
                raise BuildError(f"{release}: application rates in the site data: {gaps}")
            gaps = resale_reason_gaps(doc)
            if gaps:
                raise BuildError(f"{release}: resale rows with a blank_reason that carry "
                                 f"figures: {gaps}")
        docs[release] = doc
        # the toggle's own fields (label from launch date, run's releases table), not panel facts
        label = _table(root, release, "releases", "release")[0]["label"]
        built.append({"release": release, "label": label, "state": st, "launch_date": launch})
    missing = site_coverage({**site, "launched_built": bool(walk_rows)}, cat.panel_facts)
    if missing:
        raise BuildError(f"registered facts missing from the site-wide files: {missing}")

    out = root / "web" / "data"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.iterdir():                      # generated files only: never hand-edited
        if RELEASE_FILE.fullmatch(f.name) and f.stem not in docs:
            f.unlink()
    dump = lambda name, obj: (out / name).write_text(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for release, doc in docs.items():
        dump(f"{release}.json", doc)
        n = len(doc.get("projects", doc.get("preview", [])))
        say(f"  wrote web/data/{release}.json ({n} projects)")
    dump("mrt_exits.json", site["mrt_exits"])
    dump("planning_areas.json", site["planning_areas"])
    dump("wording.json", site["wording"])
    say(f"  wrote web/data/mrt_exits.json ({len(site['mrt_exits'])} exits), planning_areas.json "
        f"({len(site['planning_areas'])} areas), wording.json ({len(site['wording'])} entries)")
    (out / "releases.json").write_text(json.dumps(
        {"releases": built, "attribution": ATTRIBUTION, "site_links": site["site_links"]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    say(f"  wrote web/data/releases.json ({len(built)} releases)")
    for release, reason in skipped:
        say(f"  not built  {release}: {reason}")
    if unapproved:
        say(f"  NOTE  {len(unapproved)} panel_facts rows not approved yet: {', '.join(unapproved)}")

    if smoke and built:
        from pipeline import smoke_test
        if smoke_test.run(root, say=say, live_tiles_fail=False, live_tiles=live_tiles) != 0:
            raise BuildError("browser smoke test failed (see above)")
    return 2 if skipped else 0
