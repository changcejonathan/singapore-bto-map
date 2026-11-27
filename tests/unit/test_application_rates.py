"""application_rates on the real rate pages of all three releases (tests/fixtures/<release>/
rates_*.html: each page minus scripts and styles).

- 2026-02 separates town and projects with '- ', 2026-06 and 2026-11 with '▪';
- 2026-02 and 2026-06 are final ("is as at 11:59pm on <date>"), 2026-11 provisional ("the
  next and final update ... on 12 November 2026");
- 2026-11 has a CCA table with one rate and no applicant group (D3);
- the D4 rule: provisional pages keep the latest snapshot per as_at and log the others;
  final pages with different figures under one as_at fail;
- units equal supply_pricing, pooled (5-Room/ 3Gen, all 2-room Flexi, CCA), and every
  supply project x flat type is in exactly one row.
"""
import pytest
from launch_fixtures import documents, hdb, press_release, real_catalogue

from pipeline import catalogue
from pipeline.documents import TABLE_MARK, HtmlDocument
from pipeline.extractors import application_rates, project_roster, supply_pricing
from pipeline.extractors.common import ExtractionError
from pipeline.validate.rates_checks import units_match_supply
from pipeline.validate.rules import required_unless, run_slot_rules

PAGES = {"2026-02": "rates_0218.html", "2026-06": "rates_0151.html", "2026-11": "rates_0212.html"}
ANNEX_A = {"2026-02": [1, 2, 3, 4, 5, 6], "2026-06": [1, 2, 3, 4, 5, 6],
           "2026-11": [1, 2, 3, 4, 5, 6, 7]}


@pytest.fixture(scope="module")
def cat():
    return real_catalogue()


def strings(rows):
    return [{k: "" if v is None else str(v) for k, v in r.items()} for r in rows]


def roster(cat, release):
    docs = {"press_release": press_release(release)}
    sm = catalogue.match_slot(cat, "project_roster", docs)
    return strings(project_roster.extract(release, cat.slots["project_roster"], sm, docs).rows)


def page(release, name=None, tmp_path=None, edits=()):
    """The fixture page, or a copy with (old, new) text edits applied once each."""
    path = hdb(release, name or PAGES[release])
    if not edits:
        return HtmlDocument("rates", path)
    text = path.read_text(encoding="utf-8")
    for old, new in edits:
        assert text.count(old) >= 1, old
        text = text.replace(old, new, 1)
    out = tmp_path / f"edited_{len(list(tmp_path.iterdir()))}.html"
    out.write_text(text, encoding="utf-8")
    return HtmlDocument("rates", out)


def snap(cat, release, doc, ros, at=""):
    sm = catalogue.match_slot(cat, "application_rates", {"rates": doc})
    return application_rates.read_snapshot(release, cat.slots["application_rates"], sm, doc, ros, at)


def table_rows(rows, **kw):
    return [r for r in rows if all(str(r[k]) == v for k, v in kw.items())]


# ---------------------------------------------------------------- one snapshot

def test_lines_mark_tables_in_page_order(cat):
    lines = page("2026-11").lines
    marks = [i for i, l in enumerate(lines) if l.startswith(TABLE_MARK)]
    assert len(marks) == 3
    assert [lines[i - 2] for i in marks] == ["Community Care Apartments", "2-Room Flexi BTO Flats",
                                             "3-Room and Bigger BTO Flats"]
    assert all(lines[i - 1] == "Number of Applications Received as at 05 Nov 2026" for i in marks)


def test_2026_02_final_with_dash_separator(cat):
    s = snap(cat, "2026-02", page("2026-02"), roster(cat, "2026-02"))
    assert (s.as_at, s.final, len(s.rows)) == ("2026-02-11", True, 40)
    two = table_rows(s.rows, section="2-Room Flexi BTO Flats", town="Sembawang",
                     applicant_group="First-Timer Singles")
    assert len(two) == 1 and two[0]["project_names"] == "Sembawang Deck; Sembawang Voyage"
    assert (two[0]["units"], two[0]["applicants"], two[0]["rate"]) == (479, 957, "4.0")
    assert two[0]["projects_printed"] == \
        "Sembawang - Sembawang Deck (Standard)- Sembawang Voyage (Standard)"
    tampines = table_rows(s.rows, town="Tampines", flat_type_printed="4-Room",
                          applicant_group="Second-Timer Families")
    assert tampines[0]["rate"] == "39.2"
    medians = [r for r in s.rows if r["is_median"] == "true"]
    assert len(medians) == 6 and all(r["town"] == "" and r["units"] == "" for r in medians)
    assert all(r["final"] == "true" for r in s.rows)


def test_2026_06_final_and_pooled_3gen(cat):
    s = snap(cat, "2026-06", page("2026-06"), roster(cat, "2026-06"))
    assert (s.as_at, s.final, len(s.rows)) == ("2026-06-24", True, 48)
    pooled = table_rows(s.rows, town="Sembawang", flat_type_printed="5-Room/ 3Gen")
    assert {r["units"] for r in pooled} == {623}
    assert {r["applicant_group"] for r in pooled} == {"First-Timer Families", "Second-Timer Families"}


def test_2026_11_provisional_with_cca(cat):
    s = snap(cat, "2026-11", page("2026-11"), roster(cat, "2026-11"))
    assert (s.as_at, s.final, len(s.rows)) == ("2026-11-05", False, 57)
    cca = table_rows(s.rows, section="Community Care Apartments")
    assert len(cca) == 1
    assert (cca[0]["town"], cca[0]["units"], cca[0]["applicants"], cca[0]["applicant_group"],
            cca[0]["rate"]) == ("Toa Payoh", 256, 209, "", "0.8")
    assert any(l["item"] == "applicant_group blank" for l in s.log)
    assert any(l["item"] == "provisional" and "12 November 2026" in l["value"] for l in s.log)
    assert all(r["final"] == "false" for r in s.rows)


def test_blank_group_only_in_cca(cat):
    rows = [{"section": "Community Care Apartments", "applicant_group": ""},
            {"section": "2-Room Flexi BTO Flats", "applicant_group": "Seniors"}]
    rule = {"field": "applicant_group", "when_field": "section",
            "when_value": "Community Care Apartments"}
    assert required_unless("application_rates", rule, rows, {})[0]
    rows[1]["applicant_group"] = ""
    assert not required_unless("application_rates", rule, rows, {})[0]


def test_needs_exactly_one_of_final_and_provisional(cat, tmp_path):
    ros = roster(cat, "2026-02")
    neither = page("2026-02", tmp_path=tmp_path, edits=[
        ("The Number of Applications Received is as at", "Figures are as at")])
    with pytest.raises(ExtractionError, match="exactly one of final_statement"):
        snap(cat, "2026-02", neither, ros)
    both = page("2026-02", tmp_path=tmp_path, edits=[
        ("<li><div>The Number of Applications Received is as at",
         "<li><div>Then the next and final update on the number of applications received will be "
         "on 12 February 2026 at 2pm.</div></li><li><div>The Number of Applications Received is as at")])
    with pytest.raises(ExtractionError, match="exactly one of final_statement"):
        snap(cat, "2026-02", both, ros)


def test_final_date_must_equal_as_at(cat, tmp_path):
    doc = page("2026-02", tmp_path=tmp_path, edits=[("<span>11 February 2026</span>",
                                                     "<span>12 February 2026</span>")])
    with pytest.raises(ExtractionError, match="final statement date 12 February 2026"):
        snap(cat, "2026-02", doc, roster(cat, "2026-02"))


def test_projects_checked_against_roster(cat, tmp_path):
    ros = roster(cat, "2026-02")
    wrong_class = page("2026-02", tmp_path=tmp_path, edits=[
        ("- Redhill Peaks <span class=\"bto-newline\">(Prime)", "- Redhill Peaks <span class=\"bto-newline\">(Plus)")])
    with pytest.raises(ExtractionError, match="Redhill Peaks printed as Bukit Merah/Plus"):
        snap(cat, "2026-02", wrong_class, ros)
    unknown = page("2026-02", tmp_path=tmp_path, edits=[("- Redhill Peaks", "- Redhill Summit")])
    with pytest.raises(ExtractionError, match="'Redhill Summit' isn't in the roster"):
        snap(cat, "2026-02", unknown, ros)


# ---------------------------------------------------------------- D4 across snapshots

def test_d4_final_cites_the_earliest_and_logs_later_as_confirmations(cat):
    """User, 2026-11-07: a refetch of a final page with the same figures confirms the cited
    snapshot; it never moves the citation."""
    ros = roster(cat, "2026-02")
    a = snap(cat, "2026-02", page("2026-02", "rates_0212.html"), ros, "2026-11-06T02:12")
    b = snap(cat, "2026-02", page("2026-02", "rates_0218.html"), ros, "2026-11-06T02:18")
    out = application_rates.select("2026-02", [a, b])
    assert len(out.rows) == 40 and {r["source_file"] for r in out.rows} == {a.file}
    confirms = [l for l in out.log if l["item"] == "final snapshot confirms"]
    assert [l["source_file"] for l in confirms] == [b.file]
    assert f"cited {a.file}" in confirms[0]["value"]


def test_d4_final_snapshots_that_differ_fail(cat, tmp_path):
    ros = roster(cat, "2026-02")
    a = snap(cat, "2026-02", page("2026-02"), ros)
    b = snap(cat, "2026-02", page("2026-02", tmp_path=tmp_path, edits=[(">1540<", ">1541<")]), ros)
    with pytest.raises(ExtractionError, match="final pages .* print different figures as at "
                                              "2026-02-11"):
        application_rates.select("2026-02", [a, b])


def test_d4_provisional_keeps_latest_and_logs_superseded(cat, tmp_path):
    ros = roster(cat, "2026-11")
    early = snap(cat, "2026-11", page("2026-11"), ros)
    late = snap(cat, "2026-11", page("2026-11", tmp_path=tmp_path, edits=[(">209<", ">215<")]), ros)
    out = application_rates.select("2026-11", [early, late])
    assert len(out.rows) == 57 and {r["source_file"] for r in out.rows} == {late.file}
    cca = table_rows(out.rows, section="Community Care Apartments")
    assert cca[0]["applicants"] == 215
    sup = [l for l in out.log if l["item"] == "provisional snapshot superseded"]
    assert len(sup) == 1 and sup[0]["source_file"] == early.file and "figures differ" in sup[0]["value"]


def test_d4_different_as_at_dates_are_all_kept(cat, tmp_path):
    ros = roster(cat, "2026-11")
    day1 = snap(cat, "2026-11", page("2026-11"), ros)
    text = hdb("2026-11", PAGES["2026-11"]).read_text(encoding="utf-8")
    assert text.count("05 Nov 2026") == 3                  # one 'as at' line per section
    path = tmp_path / "day2.html"
    path.write_text(text.replace("05 Nov 2026", "06 Nov 2026"), encoding="utf-8")
    day2 = snap(cat, "2026-11", HtmlDocument("rates", path), ros)
    out = application_rates.select("2026-11", [day1, day2])
    assert sorted({r["as_at"] for r in out.rows}) == ["2026-11-05", "2026-11-06"]
    assert len(out.rows) == 114


def test_d4_final_and_provisional_under_one_as_at_fail(cat, tmp_path):
    ros = roster(cat, "2026-02")
    final = snap(cat, "2026-02", page("2026-02"), ros)
    prov = snap(cat, "2026-02", page("2026-02", tmp_path=tmp_path, edits=[
        ("<li><div>The Number of Applications Received is as at <span>11:59pm</span> on "
         "<span>11 February 2026</span>.</div></li>",
         "<li><div>After that, the next and final update on the number of applications received "
         "will be on 12 February 2026 at 2pm.</div></li>")]), ros)
    assert not prov.final
    with pytest.raises(ExtractionError, match="final and .* provisional; ask the user"):
        application_rates.select("2026-02", [prov, final])


# ---------------------------------------------------------------- units against supply

@pytest.fixture(scope="module")
def nov(cat, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("nov")
    docs = documents(tmp, "2026-11", ANNEX_A["2026-11"])
    sm = catalogue.match_slot(cat, "supply_pricing", docs)
    supply = strings(supply_pricing.extract("2026-11", cat.slots["supply_pricing"], sm, docs).rows)
    rates = strings(snap(cat, "2026-11", page("2026-11"), roster(cat, "2026-11")).rows)
    return supply, rates


def rule(cat):
    return next(r for r in cat.slots["application_rates"]["validation"]
                if r["rule"] == "units_match_supply")


def test_units_match_supply_with_pools(cat, nov):
    supply, rates = nov
    ok, detail = units_match_supply("application_rates", rule(cat), rates, {"supply_pricing": supply})
    assert ok, detail
    assert "20 rows" in detail


def test_units_mismatch_and_uncovered_supply_fail(cat, nov):
    supply, rates = nov
    changed = [dict(r) for r in supply]
    tengah_3gen = next(r for r in changed if r["project_name"] == "Plantation Dew"
                       and r["flat_type"] == "3Gen")
    tengah_3gen["units"] = str(int(tengah_3gen["units"]) + 1)
    ok, detail = units_match_supply("application_rates", rule(cat), rates, {"supply_pricing": changed})
    assert not ok and "Tengah 5-Room/ 3Gen" in detail
    fewer = [r for r in rates if not (r["town"] == "Geylang" and r["flat_type_printed"] == "4-Room")]
    ok, detail = units_match_supply("application_rates", rule(cat), fewer, {"supply_pricing": supply})
    assert not ok and "supply in no rate row: [('Merpati Meadow', '4-room')]" in detail


@pytest.mark.parametrize("release", sorted(PAGES))
def test_slot_rules_pass_except_supply(cat, release):
    rows = strings(snap(cat, release, page(release), roster(cat, release)).rows)
    checks = run_slot_rules("application_rates", cat.slots["application_rates"], rows, {},
                            {"units_match_supply": lambda *a: (True, "tested separately")})
    assert all(c.ok for c in checks), [c for c in checks if not c.ok]
