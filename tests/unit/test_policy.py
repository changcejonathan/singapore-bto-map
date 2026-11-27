"""Policy build on real excerpts: quote_in_source, income-ceiling versions and their names,
the keyed-file checks and the mapping checks.

The keyed rows below are test data typed from the real excerpts (classification page,
2026-06 Annex B); they are not the curated files, which the user keys.
"""
import shutil

import pytest
from conftest import REPO
from launch_fixtures import hdb, pdf_doc, press_release, real_catalogue

from pipeline import catalogue, manifest
from pipeline.extractors import income_ceilings, project_roster
from pipeline.policy import build, ceilings, quotes
from pipeline.sources import write_csv

CLASS_FILE = "hdb_flat_classification_2026-10-29.html"
JUN_ANNEX = "annex_b.pdf"
CLASS_ROWS = [
    {"policy_id": "CLASSIFICATION_2024-10", "classification": "Standard", "mop_years": "5",
     "subsidy_recovery": "none", "whole_flat_rental": "allowed_after_mop",
     "quote": "5-year MOP | Renting out of whole flat allowed after MOP | No subsidy recovery upon resale of flat",
     "source_ref": f"{CLASS_FILE} Sale Conditions table"},
    {"policy_id": "CLASSIFICATION_2024-10", "classification": "Plus", "mop_years": "10",
     "subsidy_recovery": "per_project", "whole_flat_rental": "not_allowed",
     "quote": "10-year MOP | No rental of whole flat | Subsidy recovery upon resale of flat (less than Prime)",
     "source_ref": f"{CLASS_FILE} Sale Conditions table"},
    {"policy_id": "CLASSIFICATION_2024-10", "classification": "Prime", "mop_years": "10",
     "subsidy_recovery": "per_project", "whole_flat_rental": "not_allowed",
     "quote": "Tightest | 10-year MOP | No rental of whole flat | Subsidy recovery upon resale of flat",
     "source_ref": f"{CLASS_FILE} Sale Conditions table"},
]
FIN_ROWS = [
    {"policy_id": "FINANCING_RULES_T", "rule_id": "option_fee", "flat_category": "2-room Flexi",
     "value": "500", "value_unit": "sgd",
     "quote": "An option fee of $500 is payable to book a 2-room Flexi flat",
     "source_ref": f"{JUN_ANNEX} p3 para 13"},
    {"policy_id": "FINANCING_RULES_T", "rule_id": "option_fee", "flat_category": "3-room",
     "value": "1000", "value_unit": "sgd",
     "quote": "$1,000 to book a 3-room flat", "source_ref": f"{JUN_ANNEX} p3 para 13"},
    {"policy_id": "FINANCING_RULES_T", "rule_id": "downpayment_hdb_loan", "flat_category": "",
     "value": "10", "value_unit": "percent",
     "quote": "must pay 10% or 20% of the flat price respectively as the downpayment",
     "source_ref": f"{JUN_ANNEX} p3 para 14"},
    {"policy_id": "FINANCING_RULES_T", "rule_id": "ltv_hdb_loan", "flat_category": "",
     "value": "75", "value_unit": "percent",
     "quote": "the Loan-to-Value (LTV) limit for HDB housing loans has been lowered from 80% to 75%",
     "source_ref": f"{JUN_ANNEX} p4 footnote 5"},
]


@pytest.fixture(scope="module")
def cat():
    return real_catalogue()


@pytest.fixture
def root(tmp_path):
    """A temp repo: real config, the classification excerpt and the June Annex B pages
    saved as snapshots under their real file names, with manifest rows."""
    shutil.copytree(REPO / "config", tmp_path / "config")
    (tmp_path / "data" / "curated").mkdir(parents=True)
    policy = tmp_path / "data" / "raw" / "hdb" / "policy"
    launch = tmp_path / "data" / "raw" / "hdb" / "2026-06" / "launch"
    policy.mkdir(parents=True)
    launch.mkdir(parents=True)
    shutil.copy(hdb("policy", "classification_excerpt.html"), policy / CLASS_FILE)
    annex = pdf_doc(tmp_path, "2026-06", [1, 2, 3, 4], stem="annex_b", name="annex_b")
    shutil.copy(annex.path, launch / JUN_ANNEX)
    rows = []
    for path, name, release in ((policy / CLASS_FILE, "classification", ""),
                                (launch / JUN_ANNEX, "annex_b", "2026-06")):
        rows.append({**{f: "" for f in manifest.FIELDS},
                     "path": path.relative_to(tmp_path).as_posix(),
                     "sha256": manifest.sha256_file(path), "release": release,
                     "source_name": name, "source_url": f"https://example.invalid/{name}",
                     "retrieved_at": "2026-11-06T00:00:00+08:00"})
    write_csv(tmp_path / "data" / "manifest.csv", manifest.FIELDS, rows)
    for name in ("classification_rules_entries", "financing_rules_entries",
                 "grant_tiers_entries", "allocation_quotas_entries", "policy_versions"):
        write_csv(tmp_path / "data" / "curated" / f"{name}.csv",
                  real_catalogue().tables[name]["columns"], [])
    return tmp_path


# ---------------------------------------------------------------- quote_in_source

def test_find_quote_on_the_classification_page():
    from pipeline.documents import page_text
    text = page_text(hdb("policy", "classification_excerpt.html"))
    assert quotes.find_quote(CLASS_ROWS[0]["quote"], text) == (True, "verbatim")
    ok, how = quotes.find_quote("5-year MOP | No rental of whole flat | Renting out of whole "
                                "flat allowed after MOP", text)
    assert not ok and how == "not found: 'Renting out of whole flat allowed after MOP'"  # not after the 2nd piece
    ok, how = quotes.find_quote("6-year MOP", text)
    assert not ok and "6-year MOP" in how
    ok, _ = quotes.find_quote("flats launched from the October 2024 sales exercise onwards will "
                              "be classified as Standard, Plus or Prime", text)
    assert ok


def test_find_quote_through_pdf_line_breaks_and_curly_quotes(tmp_path):
    doc = pdf_doc(tmp_path, "2026-06", [1, 3], stem="annex_b")
    p1 = " ".join(doc.page_texts[0].split())
    p3 = " ".join(doc.page_texts[1].split())
    assert "3- room" in p3                                     # the PDF breaks '3-room'
    assert quotes.find_quote("$1,000 to book a 3-room flat", p3) == (True, "ignoring line breaks")
    assert "“5-room/3Gen”" in p1                     # HDB prints curly quotes
    assert quotes.find_quote("indicate the flat type as “5-room/3Gen”", p1)[0]
    assert quotes.find_quote('indicate the flat type as "5-room/3Gen"', p1)[0]   # typed straight
    assert not quotes.find_quote("$1,500 to book a 3-room flat", p3)[0]


def test_quote_rule_reports_each_bad_row(root, cat):
    rule = quotes.rule(quotes.QuoteSources(root))
    rows = [dict(CLASS_ROWS[0]), {**CLASS_ROWS[1], "quote": "11-year MOP"},
            {**CLASS_ROWS[2], "source_ref": "not_a_snapshot.html table 1"}]
    ok, detail = rule("classification_rules", {"field": "quote"}, rows, {})
    assert not ok
    assert "'11-year MOP'" in detail and "not_a_snapshot.html: 0 manifest rows" in detail
    ok, detail = rule("financing_rules", {"field": "quote"}, FIN_ROWS, {})
    assert ok and "ignoring line breaks" in detail


def test_quote_pages_must_exist(root):
    src = quotes.QuoteSources(root)
    with pytest.raises(Exception, match="has 4 pages, not \\[9\\]"):
        src.text(f"{JUN_ANNEX} p9")


# ---------------------------------------------------------------- income-ceiling versions

def _ceiling_rows(cat, tmp_path, release, pages):
    docs = {"press_release": press_release(release),
            "annex_b": pdf_doc(tmp_path, release, pages, stem="annex_b", name="annex_b")}
    ros = project_roster.extract(release, cat.slots["project_roster"],
                                 catalogue.match_slot(cat, "project_roster", docs), docs).rows
    sm = catalogue.match_slot(cat, "income_ceilings", docs, {"ceiling_table", "extended_family_note"})
    ex = income_ceilings.extract(release, cat.slots["income_ceilings"], sm, docs,
                                 [{k: str(v) for k, v in r.items()} for r in ros])
    return [{k: str(v) for k, v in r.items()} for r in ex.rows]


def _announcement(tmp_path):
    from pipeline.documents import HtmlDocument
    a = pdf_doc(tmp_path, "policy", [1], stem="income_ceilings_announcement_annex_a",
                name="income_ceilings_announcement_annex_a")
    t = a.page(1).find_tables()[0]
    rows, log = ceilings.announcement_rows(a, 1, t.bbox)
    html = HtmlDocument("income_ceilings_announcement",
                        hdb("policy", "income_ceilings_announcement_body.html"))
    assert "apply for an HFE letter from 24 August 2026" in html.text
    return {"rows": rows, "extended": (24000, 16000), "date_text": "24 August 2026",
            "date_file": "income_ceilings_announcement_2026-11-06T0533.html",
            "table_file": a.file}, log


def test_announcement_table_a1(tmp_path):
    ann, log = _announcement(tmp_path)
    assert ann["rows"]["Previous"] == {"CCA": 14000, "2-room Flexi short lease": 14000,
                                       "2-room Flexi 99-year lease": 7000, "3-room": 14000,
                                       "4-room": 14000, "5-room": 14000}
    assert ann["rows"]["Revised"] == {"CCA": 16000, "2-room Flexi short lease": 16000,
                                      "2-room Flexi 99-year lease": 8000, "3-room": 16000,
                                      "4-room": 16000, "5-room": 16000}
    assert any("New EC" in l for l in log)                     # non-BTO columns: logged only


def test_feb_then_june_stops_on_the_3gen_category(cat, tmp_path):
    by = {"2026-02": _ceiling_rows(cat, tmp_path, "2026-02", [1, 2]),
          "2026-06": _ceiling_rows(cat, tmp_path, "2026-06", [1, 2])}
    with pytest.raises(ceilings.PolicyError, match=r"2026-06 prints \['3Gen'\] at \[21000\]"):
        ceilings.group(by)


def test_june_then_november_two_named_versions(cat, tmp_path):
    by = {"2026-06": _ceiling_rows(cat, tmp_path, "2026-06", [1, 2]),
          "2026-11": _ceiling_rows(cat, tmp_path, "2026-11", [1, 2])}
    versions = ceilings.group(by)
    ann, _ = _announcement(tmp_path)
    ceilings.name_versions(versions, ann)
    old, new = versions
    assert old.policy_id == "INCOME_CEILINGS_2026-06" and old.effective_from == ""
    assert old.superseded_by == "INCOME_CEILINGS_2026-08"
    assert any("'Previous' row" in n for n in old.notes)
    assert any("not an effective date" in n for n in old.notes)
    assert new.policy_id == "INCOME_CEILINGS_2026-08" and new.effective_from == "2026-08-24"
    assert new.superseded_by == "" and new.releases == ["2026-11"]
    table = ceilings.table_rows(versions)
    assert {r["category"] for r in table if r["policy_id"] == new.policy_id} == {
        "CCA", "2-room Flexi short lease", "2-room Flexi 99-year lease", "3-room", "4-room",
        "5-room", "3Gen"}


def test_same_values_join_one_version(cat, tmp_path):
    rows = _ceiling_rows(cat, tmp_path, "2026-06", [1, 2])
    again = [{**r, "release": "2026-09"} for r in rows]
    versions = ceilings.group({"2026-06": rows, "2026-09": again})
    assert len(versions) == 1 and versions[0].releases == ["2026-06", "2026-09"]


def test_without_announcement_no_dates(cat, tmp_path):
    versions = ceilings.group({"2026-11": _ceiling_rows(cat, tmp_path, "2026-11", [1, 2])})
    ceilings.name_versions(versions, None)
    assert versions[0].policy_id == "INCOME_CEILINGS_2026-11"
    assert versions[0].effective_from == ""


# ---------------------------------------------------------------- keyed files

def _write(root, name, rows, cat):
    write_csv(root / "data" / "curated" / f"{name}.csv", cat.tables[name]["columns"], rows)


def test_empty_keyed_files_are_pending_not_failures(root, cat):
    res = build.Result()
    assert build._keyed(root, cat, quotes.QuoteSources(root), res) == {}
    assert not res.failed and len(res.pending) == 4


def test_keyed_classification_passes_and_bad_quote_fails(root, cat):
    _write(root, "classification_rules_entries", CLASS_ROWS, cat)
    res = build.Result()
    keyed = build._keyed(root, cat, quotes.QuoteSources(root), res)
    assert keyed["classification_rules"] == CLASS_ROWS and not res.failed
    _write(root, "classification_rules_entries",
           [CLASS_ROWS[0], CLASS_ROWS[1], {**CLASS_ROWS[2], "quote": "Tightest | 12-year MOP"}], cat)
    res = build.Result()
    assert "classification_rules" not in build._keyed(root, cat, quotes.QuoteSources(root), res)
    assert [c for c in res.failed if c.rule == "quote_in_source quote"]


def test_keyed_classification_needs_all_three(root, cat):
    _write(root, "classification_rules_entries", CLASS_ROWS[:2], cat)
    res = build.Result()
    build._keyed(root, cat, quotes.QuoteSources(root), res)
    assert [c for c in res.failed if c.rule.startswith("sequence")]


def test_policy_versions_rows(root, cat):
    _write(root, "classification_rules_entries", CLASS_ROWS, cat)
    res = build.Result()
    keyed = build._keyed(root, cat, quotes.QuoteSources(root), res)
    _write(root, "policy_versions", [], cat)
    assert build._versions_file(root, cat, keyed, quotes.QuoteSources(root), res) == []
    assert "CLASSIFICATION_2024-10 (classification_rules entries) has no policy_versions row" \
        in res.failed[-1].detail
    good = {"policy_id": "CLASSIFICATION_2024-10", "domain": "classification_rules",
            "effective_from": "2024-10", "superseded_by": "",
            "quote": "flats launched from the October 2024 sales exercise onwards will be classified",
            "source_ref": f"{CLASS_FILE} applicability paragraph", "notes": ""}
    _write(root, "policy_versions", [good], cat)
    res = build.Result()
    reg = build._versions_file(root, cat, keyed, quotes.QuoteSources(root), res)
    assert not res.failed
    assert reg[0]["effective_from"] == "2024-10" and reg[0]["source_file"] == CLASS_FILE
    assert reg[0]["source_url"] == "https://example.invalid/classification"
    for bad, text in (({**good, "quote": ""}, "effective_from without a quote"),
                      ({**good, "quote": "launched from the June 2025 sales exercise"}, "quote not found"),
                      ({**good, "domain": "income_ceilings"}, "not a keyed domain"),
                      ({**good, "superseded_by": "NOPE"}, "superseded_by 'NOPE'")):
        _write(root, "policy_versions", [bad], cat)
        res = build.Result()
        build._versions_file(root, cat, keyed, quotes.QuoteSources(root), res)
        assert res.failed and text in res.failed[-1].detail, (text, res.failed)


# ---------------------------------------------------------------- mapping checks

def test_financing_figures_must_be_printed_in_the_release_annex(tmp_path, cat):
    docs = {"press_release": press_release("2026-06"),
            "annex_b": pdf_doc(tmp_path, "2026-06", [1, 2, 3, 4], stem="annex_b", name="annex_b")}
    keyed = {"financing_rules": FIN_ROWS}
    ok, detail = build._check_financing_mapping(cat, docs, "FINANCING_RULES_T", "annex_b.pdf p3 p4", keyed)
    assert ok, detail
    wrong = {"financing_rules": FIN_ROWS + [{**FIN_ROWS[0], "flat_category": "CCA", "value": "600"}]}
    ok, detail = build._check_financing_mapping(cat, docs, "FINANCING_RULES_T", "annex_b.pdf p3 p4", wrong)
    assert not ok and "option_fee $600" in detail
    ok, detail = build._check_financing_mapping(cat, docs, "FINANCING_RULES_T", "annex_b.pdf p1", keyed)
    assert not ok                                              # figures are on p3 and p4, not p1


def test_classification_mop_checked_against_press_release(tmp_path, cat):
    for release in ("2026-06", "2026-11"):                     # Nov rewords the sentence
        docs = {"press_release": press_release(release)}
        ok, detail = build._check_classification_mapping(
            cat, docs, "CLASSIFICATION_2024-10", {"classification_rules": CLASS_ROWS})
        assert ok, detail
    wrong = [CLASS_ROWS[0], {**CLASS_ROWS[1], "mop_years": "5"}, CLASS_ROWS[2]]
    ok, detail = build._check_classification_mapping(
        cat, {"press_release": press_release("2026-06")}, "CLASSIFICATION_2024-10",
        {"classification_rules": wrong})
    assert not ok and "['Plus']" in detail


ADD_3GEN = [{"version_first_release": "2026-02", "category": "3Gen", "from_release": "2026-06",
             "decided": "test", "source_note": "Jun annex"}]


def test_recorded_addition_puts_3gen_in_the_feb_version(cat, tmp_path):
    by = {"2026-02": _ceiling_rows(cat, tmp_path, "2026-02", [1, 2]),
          "2026-06": _ceiling_rows(cat, tmp_path, "2026-06", [1, 2])}
    offered = {"2026-02": {"2-room Flexi", "3-room", "4-room", "5-room"}}
    (v,) = ceilings.group(by, ADD_3GEN, offered)
    assert v.releases == ["2026-02", "2026-06"] and v.ceilings["3Gen"] == 21000
    assert v.refs["3Gen"].endswith("p1 Table B; p1 note")       # June's table, not Feb's B(1)
    assert any(n.startswith("3Gen added from 2026-06") for n in v.notes)
    ann, _ = _announcement(tmp_path)
    log = ceilings.name_versions([v], ann)
    assert v.policy_id == "INCOME_CEILINGS_2026-02" and v.effective_from == ""
    assert any("['3Gen'] not printed in the announcement" in l for l in log)


def test_addition_refused_if_an_earlier_release_offered_it_or_is_unknown(cat, tmp_path):
    by = {"2026-02": _ceiling_rows(cat, tmp_path, "2026-02", [1, 2]),
          "2026-06": _ceiling_rows(cat, tmp_path, "2026-06", [1, 2])}
    with pytest.raises(ceilings.PolicyError, match="2026-02 offered 3Gen"):
        ceilings.group(by, ADD_3GEN, {"2026-02": {"3Gen"}})
    with pytest.raises(ceilings.PolicyError, match="no supply_pricing"):
        ceilings.group(by, ADD_3GEN, {})
    other = [{**ADD_3GEN[0], "from_release": "2026-09"}]           # decision for another release
    with pytest.raises(ceilings.PolicyError, match=r"2026-06 prints \['3Gen'\]"):
        ceilings.group(by, other, {"2026-02": set()})
