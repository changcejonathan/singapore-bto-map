"""python -m pipeline policy: the versioned policy tables, the registry and the mapping check.

Inputs:
- income ceilings: data/interim/<release>/income_ceilings.csv, written by `run <release>`
  for each launched or closed release (its checks must have passed);
- the 22 August 2026 announcement snapshots (effective date and cross-check);
- the keyed files data/curated/<domain>_entries.csv and data/curated/policy_versions.csv;
- data/curated/policy_mapping.csv, one row per release and domain.

Writes data/interim/policy/checks.csv and log.csv, and, when no check fails,
data/processed/policy/<table>.csv. Touches no release folder.

Exit: 0 complete; 1 a check failed (nothing processed is written); 2 nothing failed but
inputs are still pending (an empty keyed file, an unmapped release): the tables that could
be built are written, and the pending items are listed.
"""
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from pipeline import catalogue, documents, manifest
from pipeline.documents import DocumentError, squash
from pipeline.policy import ceilings, quotes
from pipeline.sources import read_csv, write_csv
from pipeline.state import releases as list_releases
from pipeline.validate.rules import Check, run_slot_rules

DOMAINS = ["income_ceilings", "financing_rules", "classification_rules", "grant_tiers",
           "allocation_quotas"]
KEYED = DOMAINS[1:]
LAUNCH_STATES = {"launched", "closed"}
ANNOUNCEMENT_PARTS = {"announcement_effective_date", "announcement_hfe_rules",
                      "announcement_ceiling_table", "announcement_extended_note"}
DATE = re.compile(r"\d{4}-\d{2}(-\d{2})?")


@dataclass
class Result:
    checks: list = field(default_factory=list)
    log: list = field(default_factory=list)
    pending: list = field(default_factory=list)
    tables: dict = field(default_factory=dict)

    def check(self, slot, rule, ok, detail):
        self.checks.append(Check(slot, rule, ok, detail))
        return ok

    @property
    def failed(self):
        return [c for c in self.checks if not c.ok]


def curated(root, name):
    return root / "data" / "curated" / f"{name}.csv"


def interim_policy(root):
    return root / "data" / "interim" / "policy"


def processed_policy(root):
    return root / "data" / "processed" / "policy"


# ---------------------------------------------------------------- income ceilings

def _income_inputs(root, releases, res):
    by_release = {}
    for rel in releases:
        folder = root / "data" / "interim" / rel
        path = folder / "income_ceilings.csv"
        if not path.exists():
            res.pending.append(f"income_ceilings: {rel} not extracted yet (run {rel})")
            continue
        _, checks = read_csv(folder / "checks.csv")
        bad = [c for c in checks if c["slot"] == "income_ceilings" and c["ok"] != "pass"]
        if not any(c["slot"] == "income_ceilings" for c in checks) or bad:
            res.check("income_ceilings", f"{rel} extraction checks", False,
                      f"{len(bad)} failed" if bad else "no checks recorded; rerun the release")
            continue
        by_release[rel] = read_csv(path)[1]
    return by_release


def _announcement(root, cat, res):
    snaps = {n: r for n, r in documents.latest_policy_snapshots(root).items()
             if n.startswith("income_ceilings_announcement")}
    if not snaps:
        res.log.append("announcement not captured: no effective dates for income ceilings")
        return None
    docs = {n: documents.open_document(root, r) for n, r in snaps.items()}
    try:
        sm = catalogue.match_slot(cat, "income_ceilings", docs, ANNOUNCEMENT_PARTS)
        res.log += sm.notes
        date = sm.one("announcement_effective_date")
        hfe = sm.one("announcement_hfe_rules")
        table = sm.one("announcement_ceiling_table")
        note = sm.one("announcement_extended_note")
        rows, log = ceilings.announcement_rows(docs[table.source_name], table.table_page,
                                               table.table_bbox)
        res.log += log
        m_date = re.search(r"(\d{1,2} \w+ \d{4})", date.text)
        m_hfe = re.search(r"(\d{1,2} \w+ \d{4})", hfe.text)
        res.check("income_ceilings", "announcement dates agree", m_date.group(1) == m_hfe.group(1),
                  f"{date.file}: {m_date.group(1)}; {hfe.file}: {m_hfe.group(1)}")
        spec = next(x for x in cat.slots["income_ceilings"]["signature"]
                    if x["part"] == "announcement_extended_note")
        ext = re.search(spec["pattern"], note.text)
        return {"rows": rows, "extended": (int(ext.group(1).replace(",", "")),
                                           int(ext.group(2).replace(",", ""))),
                "date_text": m_date.group(1), "date_file": date.file,
                "table_file": table.file, "hfe_file": hfe.file, "hfe_text": hfe.text}
    finally:
        for d in docs.values():
            d.close()


def _income_versions(root, cat, releases, res):
    by_release = _income_inputs(root, releases, res)
    if not by_release:
        return [], by_release, None
    ann = _announcement(root, cat, res)
    try:
        offered = {}
        for rel in by_release:
            path = root / "data" / "interim" / rel / "supply_pricing.csv"
            if path.exists():
                offered[rel] = {r["flat_type"] for r in read_csv(path)[1]}
        versions = ceilings.group(by_release, cat.settings.get("income_ceiling_additions"),
                                  offered)
        res.log += ceilings.name_versions(versions, ann)
    except ceilings.PolicyError as e:
        res.check("income_ceilings", "versions", False, str(e))
        return [], by_release, ann
    res.check("income_ceilings", "versions", True,
              "; ".join(f"{v.policy_id}: {', '.join(v.releases)}" for v in versions))
    if ann:
        a1 = lambda n: n.startswith("equals the") and "Table A1" in n
        matched = [v for v in versions if any(a1(n) for n in v.notes)]
        res.check("income_ceilings", "announcement Table A1 cross-check",
                  any(v.effective_from for v in versions),
                  "; ".join(f"{v.policy_id}: {[n for n in v.notes if a1(n)]}"
                            for v in matched) or "no version equals the Revised row")
    return versions, by_release, ann


def _income_registry(root, versions):
    out = []
    for v in versions:
        rows = [documents.snapshot_by_file(root, f) for _, f in v.files]
        out.append({"policy_id": v.policy_id, "domain": "income_ceilings",
                    "effective_from": v.effective_from, "superseded_by": v.superseded_by,
                    "source_name": "; ".join(dict.fromkeys(r["source_name"] for r in rows)),
                    "source_file": "; ".join(PurePosixPath(r["path"]).name for r in rows),
                    "source_url": "; ".join(dict.fromkeys(r["source_url"] for r in rows)),
                    "retrieved_at": "; ".join(dict.fromkeys(r["retrieved_at"] for r in rows)),
                    "notes": "; ".join(v.notes)})
    return out


# ---------------------------------------------------------------- keyed domains

def _keyed(root, cat, sources, res):
    """{domain: rows} of keyed files that hold rows and passed every rule."""
    out = {}
    custom = {"quote_in_source": quotes.rule(sources)}
    for domain in KEYED:
        name = f"{domain}_entries"
        path = curated(root, name)
        if not path.exists():
            res.check(domain, f"{name}.csv", False, "missing (it should exist, header only)")
            continue
        columns, rows = read_csv(path)
        if columns != cat.tables[name]["columns"]:
            res.check(domain, f"{name}.csv columns", False, f"{columns}")
            continue
        if not rows:
            res.pending.append(f"{domain}: data/curated/{name}.csv is empty, waiting to be keyed")
            continue
        no_ref = [r["policy_id"] for r in rows if not r["source_ref"].strip()]
        res.check(domain, "source_ref filled", not no_ref, f"blank in {no_ref}" if no_ref else
                  f"{len(rows)} rows")
        checks = run_slot_rules(domain, cat.slots[domain], rows, {}, custom)
        res.checks += checks
        if all(c.ok for c in checks) and not no_ref:
            out[domain] = rows
    return out


def _versions_file(root, cat, keyed, sources, res):
    """Registry rows for the keyed domains, from policy_versions.csv."""
    path = curated(root, "policy_versions")
    if not path.exists():
        res.check("policy_versions", "policy_versions.csv", False, "missing")
        return []
    columns, rows = read_csv(path)
    if columns != cat.tables["policy_versions"]["columns"]:
        res.check("policy_versions", "columns", False, f"{columns}")
        return []
    ids_by_domain = {d: list(dict.fromkeys(r["policy_id"] for r in rs)) for d, rs in keyed.items()}
    problems, by_id = [], {}
    for r in rows:
        pid = r["policy_id"]
        if pid in by_id:
            problems.append(f"{pid}: listed twice")
        by_id[pid] = r
        if r["domain"] not in KEYED:
            problems.append(f"{pid}: domain {r['domain']!r} is not a keyed domain (income-ceiling "
                            f"versions are built from the annexes)")
        if r["effective_from"] and not DATE.fullmatch(r["effective_from"]):
            problems.append(f"{pid}: effective_from {r['effective_from']!r} is not YYYY-MM[-DD]")
        if r["effective_from"] and not r["quote"]:
            problems.append(f"{pid}: effective_from without a quote stating it")
        if r["quote"]:
            try:
                ok, how = quotes.find_quote(r["quote"], sources.text(r["source_ref"])[0])
            except DocumentError as e:
                ok, how = False, str(e)
            if not ok:
                problems.append(f"{pid}: quote {how}")
    for r in rows:
        sup = r["superseded_by"]
        if sup and (sup not in by_id or by_id[sup]["domain"] != r["domain"]):
            problems.append(f"{r['policy_id']}: superseded_by {sup!r} is not a {r['domain']} version")
    for domain, ids in ids_by_domain.items():
        for pid in ids:
            if pid not in by_id:
                problems.append(f"{pid} ({domain} entries) has no policy_versions row")
            elif by_id[pid]["domain"] != domain:
                problems.append(f"{pid}: entries in {domain}, policy_versions says {by_id[pid]['domain']}")
    keyed_ids = {pid for ids in ids_by_domain.values() for pid in ids}
    orphans = sorted(pid for pid, r in by_id.items() if r["domain"] in keyed and pid not in keyed_ids)
    problems += [f"{pid}: policy_versions row with no entries" for pid in orphans]
    res.check("policy_versions", "rows", not problems, "; ".join(problems) or f"{len(rows)} rows")
    if problems:
        return []
    out = []
    for domain, entries in keyed.items():
        for pid in ids_by_domain[domain]:
            v = by_id[pid]
            files = list(dict.fromkeys(quotes.split_ref(e["source_ref"])[0]
                                       for e in entries if e["policy_id"] == pid))
            snaps = [documents.snapshot_by_file(root, f) for f in files]
            out.append({"policy_id": pid, "domain": domain, "effective_from": v["effective_from"],
                        "superseded_by": v["superseded_by"],
                        "source_name": "; ".join(dict.fromkeys(s["source_name"] for s in snaps)),
                        "source_file": "; ".join(files),
                        "source_url": "; ".join(dict.fromkeys(s["source_url"] for s in snaps)),
                        "retrieved_at": "; ".join(dict.fromkeys(s["retrieved_at"] for s in snaps)),
                        "notes": v["notes"] or ("effective_from not stated in any captured source"
                                                if not v["effective_from"] else "")})
    return out


# ---------------------------------------------------------------- mapping

def _release_docs(root, release):
    return {n: documents.open_document(root, r)
            for n, r in documents.latest_snapshots(root, release).items()}


def _check_income_mapping(release, policy_id, versions, by_release):
    v = next((v for v in versions if v.policy_id == policy_id), None)
    if v is None:
        return False, f"{policy_id} is not an income-ceiling version"
    rows = by_release.get(release)
    if rows is None:
        return False, f"{release} has no extracted income ceilings"
    got, ext, nuc, _, file = ceilings.release_values(release, rows)
    diff = sorted(c for c in got if v.ceilings.get(c) != got[c])
    if diff or (ext, nuc) != (v.extended, v.nucleus):
        return False, f"{file} differs from {policy_id} in {diff or 'the extended-family note'}"
    return True, f"{file}: all {len(got)} categories and the note equal {policy_id}"


def _figure(row):
    value = float(row["value"])
    text = f"{int(value):,}" if value == int(value) else f"{value:g}"
    return f"${text}" if row["value_unit"] == "sgd" else f"{text}%"


def _check_financing_mapping(cat, docs, policy_id, checked_against, keyed):
    rows = [r for r in keyed.get("financing_rules", []) if r["policy_id"] == policy_id]
    if not rows:
        return False, f"{policy_id} has no financing_rules entries"
    name = catalogue.resolve_role(cat, "admin_annex", docs)
    doc = docs[name]
    pages = [int(p) for p in re.findall(r"\bp(\d+)\b", checked_against)]
    text = squash(" ".join(doc.page_texts[p - 1] for p in pages) if pages else
                  " ".join(doc.page_texts))
    missing = sorted({f"{r['rule_id']} {_figure(r)}" for r in rows if _figure(r) not in text})
    where = f"{doc.file} {'p' + ','.join(map(str, pages)) if pages else '(all pages)'}"
    return not missing, (f"not printed in {where}: {missing}" if missing else
                         f"every figure of {policy_id} is printed in {where}")


def _check_classification_mapping(cat, docs, policy_id, keyed):
    rows = {r["classification"]: r for r in keyed.get("classification_rules", [])
            if r["policy_id"] == policy_id}
    if not rows:
        return False, f"{policy_id} has no classification_rules entries"
    sm = catalogue.match_slot(cat, "subsidy_recovery", docs, {"mop_sentence"})
    hits = sm.parts.get("mop_sentence") or []
    if len(hits) != 1:
        return False, f"press release MOP sentence matched {len(hits)} times"
    years = int(re.search(r"(\d+)-year", hits[0].text).group(1))
    text = docs[hits[0].source_name].text
    at = text.find(hits[0].text)
    if "Plus and Prime" not in text[max(0, at - 200):at + 300]:
        return False, f"{hits[0].file}: MOP sentence doesn't name Plus and Prime"
    bad = [c for c in ("Plus", "Prime") if c not in rows or str(rows[c]["mop_years"]) != str(years)]
    return not bad, (f"{hits[0].file}: {years}-year MOP for Plus and Prime; {policy_id} differs "
                     f"for {bad}" if bad else
                     f"{hits[0].file}: {years}-year MOP for Plus and Prime = {policy_id} "
                     f"(Standard isn't in the sentence)")


def _mapping(root, cat, releases, registry, versions, by_release, keyed, res):
    path = curated(root, "policy_mapping")
    if not path.exists():
        res.pending.append("data/curated/policy_mapping.csv does not exist yet")
        return []
    columns, rows = read_csv(path)
    if columns != cat.tables["policy_mapping"]["columns"]:
        res.check("policy_mapping", "columns", False, f"{columns}")
        return []
    domain_of = {r["policy_id"]: r["domain"] for r in registry}
    manifest_files = {PurePosixPath(r["path"]).name for r in manifest.read(root)}
    seen = defaultdict(list)
    for r in rows:
        seen[(r["release"], r["domain"])].append(r)
    problems = [f"{k}: {len(v)} rows" for k, v in seen.items() if len(v) > 1]
    problems += [f"unknown domain {d!r} ({rel})" for rel, d in seen if d not in DOMAINS]
    problems += [f"{rel} is not a launched or closed release" for rel in {k[0] for k in seen}
                 if rel not in releases]
    for rel in releases:
        for d in DOMAINS:
            if (rel, d) not in seen:
                problems.append(f"no row for {rel} {d}")
    for r in rows:
        if r["exception_note"]:
            cited = [f for f in manifest_files if f in r["exception_note"]]
            if not cited:
                problems.append(f"{r['release']} {r['domain']}: exception_note cites no "
                                f"captured snapshot by file name")
        if not r["checked_against"].strip():
            problems.append(f"{r['release']} {r['domain']}: checked_against is blank")
    res.check("policy_mapping", "rows", not problems, "; ".join(problems) or f"{len(rows)} rows")
    if problems:
        return []

    for rel in releases:
        docs = None
        try:
            for d in DOMAINS:
                r = seen[(rel, d)][0]
                pid = r["policy_id"]
                if not pid:
                    res.pending.append(f"policy_mapping {rel} {d}: policy_id not filled yet")
                    continue
                if domain_of.get(pid) != d:
                    res.check("policy_mapping", f"{rel} {d}", False,
                              f"{pid} is not a built {d} version")
                    continue
                if d == "income_ceilings":
                    ok, detail = _check_income_mapping(rel, pid, versions, by_release)
                elif d == "financing_rules":
                    docs = docs or _release_docs(root, rel)
                    ok, detail = _check_financing_mapping(cat, docs, pid, r["checked_against"], keyed)
                elif d == "classification_rules":
                    docs = docs or _release_docs(root, rel)
                    ok, detail = _check_classification_mapping(cat, docs, pid, keyed)
                else:
                    ok, detail = True, (f"{pid}: checked by reading ({r['checked_against']}), "
                                        f"not by the pipeline")
                res.check("policy_mapping", f"{rel} {d}", ok, detail)
        finally:
            for doc in (docs or {}).values():
                doc.close()
    unconfirmed = [f"{r['release']} {r['domain']}" for r in rows if r["policy_id"] and not r["checked_on"]]
    if unconfirmed:
        res.pending.append(f"policy_mapping: not confirmed yet (checked_on blank): {unconfirmed}")
    return rows


# ---------------------------------------------------------------- build

def build(root):
    cat = catalogue.load(root)
    res = Result()
    releases = list_releases(root, LAUNCH_STATES)
    sources = quotes.QuoteSources(root)

    versions, by_release, _ = _income_versions(root, cat, releases, res)
    keyed = _keyed(root, cat, sources, res)
    registry = _income_registry(root, versions) + _versions_file(root, cat, keyed, sources, res)
    res.tables["policy_registry"] = registry
    res.tables["income_ceilings"] = ceilings.table_rows(versions)
    for d in KEYED:
        res.tables[d] = keyed.get(d, [])
    res.checks += _check_table_keys(cat, res.tables)
    _mapping(root, cat, releases, registry, versions, by_release, keyed, res)
    return res


def _check_table_keys(cat, tables):
    out = []
    for name, rows in tables.items():
        key = cat.tables[name]["key"]
        keys = [tuple(str(r[k]) for k in key) for r in rows]
        dupes = sorted({k for k in keys if keys.count(k) > 1})
        out.append(Check(name, f"table key {key}", not dupes,
                         f"duplicate keys {dupes}" if dupes else f"{len(rows)} rows, keys unique"))
    return out


def run(root, say=print):
    res = build(root)
    folder = interim_policy(root)
    folder.mkdir(parents=True, exist_ok=True)
    write_csv(folder / "checks.csv", ["slot", "rule", "ok", "detail"],
              [{"slot": c.slot, "rule": c.rule, "ok": "pass" if c.ok else "FAIL",
                "detail": c.detail} for c in res.checks])
    write_csv(folder / "log.csv", ["kind", "detail"],
              [{"kind": "note", "detail": n} for n in res.log]
              + [{"kind": "pending", "detail": p} for p in res.pending])
    for c in res.checks:
        say(f"  {'pass' if c.ok else 'FAIL'}  {c.slot}: {c.rule}: {c.detail}")
    for n in res.log:
        say(f"  note  {n}")
    for p in res.pending:
        say(f"  pending  {p}")
    if res.failed:
        say(f"policy: {len(res.failed)} check(s) failed; data/processed/policy/ not written")
        return 1
    out = processed_policy(root)
    out.mkdir(parents=True, exist_ok=True)
    cat = catalogue.load(root)
    for name, rows in res.tables.items():
        columns = cat.tables[name]["columns"]
        write_csv(out / f"{name}.csv", columns, [{c: r.get(c, "") for c in columns} for r in rows])
        say(f"  wrote data/processed/policy/{name}.csv ({len(rows)} rows)")
    if res.pending:
        say(f"policy: not complete, {len(res.pending)} item(s) pending")
        return 2
    say(f"policy: OK, {len(res.checks)} checks passed")
    return 0
