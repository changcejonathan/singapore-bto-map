import pytest
from conftest import write_sources, write_status

from pipeline import sources
from pipeline.config import load_settings

STATES = ["preview", "launched", "closed"]
NAMES = {"press_release", "rates", "preview"}


def status_problems(tmp_path, rows):
    path = tmp_path / "status.csv"
    write_status(path, rows)
    return sources.validate_status(path, STATES, NAMES)


# ---------------------------------------------------------------- status.csv

def test_status_forward_order_passes(tmp_path):
    assert status_problems(tmp_path, [
        ("preview", "2026-07-01", "preview", ""),
        ("launched", "2026-11-04", "press_release", ""),
        ("closed", "2026-11-12", "rates", ""),
    ]) == []


def test_status_skipping_a_state_is_allowed(tmp_path):
    assert status_problems(tmp_path, [
        ("launched", "2026-02-10", "press_release", ""),
        ("closed", "2026-02-18", "rates", ""),
    ]) == []
    assert status_problems(tmp_path, [
        ("preview", "2026-07-01", "preview", ""),
        ("closed", "2026-11-12", "rates", ""),
    ]) == []


def test_status_header_only_passes(tmp_path):
    assert status_problems(tmp_path, []) == []


def test_status_backwards_rejected(tmp_path):
    problems = status_problems(tmp_path, [
        ("launched", "2026-11-04", "press_release", ""),
        ("preview", "2026-11-05", "preview", ""),
    ])
    assert len(problems) == 1 and "does not move forward" in problems[0]


def test_status_repeated_state_rejected(tmp_path):
    problems = status_problems(tmp_path, [
        ("launched", "2026-11-04", "press_release", ""),
        ("launched", "2026-11-05", "press_release", ""),
    ])
    assert len(problems) == 1 and "does not move forward" in problems[0]


def test_status_unknown_evidence_rejected(tmp_path):
    problems = status_problems(tmp_path, [("launched", "2026-11-04", "annex_z", "")])
    assert len(problems) == 1 and "evidence 'annex_z'" in problems[0]


def test_status_blank_evidence_rejected(tmp_path):
    assert status_problems(tmp_path, [("launched", "2026-11-04", "", "")])


def test_status_unknown_state_and_bad_dates_rejected(tmp_path):
    problems = status_problems(tmp_path, [
        ("open", "2026-11-04", "press_release", ""),
        ("launched", "4 Nov 2026", "press_release", ""),
        ("closed", "2026-1-12", "rates", ""),
    ])
    assert len(problems) == 3


def test_status_dates_must_not_decrease(tmp_path):
    problems = status_problems(tmp_path, [
        ("launched", "2026-11-04", "press_release", ""),
        ("closed", "2026-11-03", "rates", ""),
    ])
    assert len(problems) == 1 and "before" in problems[0]
    assert status_problems(tmp_path, [
        ("launched", "2026-11-04", "press_release", ""),
        ("closed", "2026-11-04", "rates", ""),
    ]) == []


def test_status_wrong_columns_rejected(tmp_path):
    path = tmp_path / "status.csv"
    path.write_text("state,date,evidence,note\n", encoding="utf-8")
    assert "columns" in sources.validate_status(path, STATES, NAMES)[0]


# ---------------------------------------------------------------- sources.csv

KINDS = ["pdf", "html", "js_page", "datagovsg", "datagovsg_metadata", "manual"]
STAGES = ["preview", "launch", "rates"]
GOOD = {"name": "press_release", "stage": "launch", "url": "https://www.hdb.gov.sg/x",
        "kind": "html", "repeat": "no"}


def sources_problems(tmp_path, rows, stages=STAGES):
    path = tmp_path / "sources.csv"
    write_sources(path, rows)
    return sources.validate_sources(path, stages, KINDS)


def test_sources_good_rows_pass(tmp_path):
    assert sources_problems(tmp_path, [
        GOOD,
        {"name": "rates", "stage": "rates", "url": "", "kind": "js_page", "repeat": "yes"},
        {"name": "site_plan_plantation_dew", "stage": "launch", "kind": "manual",
         "repeat": "no"},
    ]) == []


@pytest.mark.parametrize("change, expect", [
    ({"name": "Press-Release"}, "snake_case"),
    ({"name": "press_release_"}, "snake_case"),
    ({"stage": ""}, "stage"),
    ({"stage": "policy"}, "stage"),
    ({"kind": "image"}, "kind"),
    ({"repeat": "Yes"}, "repeat"),
    ({"url": "ftp://x"}, "http(s)"),
    ({"url": "www.hdb.gov.sg"}, "http(s)"),
    ({"kind": "datagovsg", "url": "https://data.gov.sg/datasets?query=x"}, "resultId"),
])
def test_sources_bad_values_rejected(tmp_path, change, expect):
    problems = sources_problems(tmp_path, [{**GOOD, **change}])
    assert len(problems) == 1 and expect in problems[0]


DATASET = {"name": "resale_prices", "stage": "launch", "kind": "datagovsg", "repeat": "no",
           "url": "https://data.gov.sg/datasets?resultId=d_8b84"}
META = {"name": "resale_prices_metadata", "stage": "launch", "kind": "datagovsg_metadata",
        "repeat": "no",
        "url": "https://api-production.data.gov.sg/v2/public/api/datasets/d_8b84/metadata"}


def test_metadata_row_for_a_listed_dataset_passes(tmp_path):
    assert sources_problems(tmp_path, [DATASET, META]) == []


@pytest.mark.parametrize("rows, expect", [
    ([DATASET, {**META, "url": "https://data.gov.sg/datasets?resultId=d_8b84"}], "is not https://"),
    ([META], "which no datagovsg row in this list has"),
])
def test_metadata_row_needs_the_api_url_of_a_listed_dataset(tmp_path, rows, expect):
    problems = sources_problems(tmp_path, rows)
    assert len(problems) == 1 and expect in problems[0]


def test_sources_duplicate_name_rejected(tmp_path):
    problems = sources_problems(tmp_path, [GOOD, GOOD])
    assert len(problems) == 1 and "duplicate" in problems[0]


def test_sources_policy_list_needs_policy_stage(tmp_path):
    row = {**GOOD, "name": "grants", "stage": "policy"}
    assert sources_problems(tmp_path, [row], stages=["policy"]) == []
    assert sources_problems(tmp_path, [{**row, "stage": ""}], stages=["policy"])


def test_sources_exact_columns(tmp_path):
    path = tmp_path / "sources.csv"
    path.write_text("name,stage,url,kind,repeat\n", encoding="utf-8")
    assert "columns" in sources.validate_sources(path, STAGES, KINDS)[0]
    path.write_text("name,stage,kind,url,repeat,notes\n", encoding="utf-8")
    assert "columns" in sources.validate_sources(path, STAGES, KINDS)[0]


def test_every_problem_is_reported(tmp_path):
    bad = {"name": "X", "stage": "", "url": "x", "kind": "", "repeat": ""}
    assert len(sources_problems(tmp_path, [bad])) == 5


# ---------------------------------------------------------------- new-release and check

def test_new_release_creates_files_and_refuses_twice(repo):
    created = sources.new_release(repo, "2027-02")
    assert repo / "config/releases/2027-02/sources.csv" in created
    for stage in ("preview", "launch", "rates"):
        assert (repo / "data/raw/hdb/2027-02" / stage).is_dir()
    cols, rows = sources.read_csv(repo / "config/releases/2027-02/sources.csv")
    assert [(r["name"], r["stage"], r["kind"], r["repeat"], r["url"]) for r in rows] == [
        ("preview", "preview", "manual", "no", ""),
        ("press_release", "launch", "html", "no", ""),
        ("rates", "rates", "js_page", "yes", ""),
    ]
    assert sources.read_csv(repo / "config/releases/2027-02/status.csv") == (
        sources.STATUS_COLUMNS, [])
    assert sources.check(repo, "2027-02") == []
    with pytest.raises(FileExistsError):
        sources.new_release(repo, "2027-02")


def test_new_release_rejects_bad_id(repo):
    with pytest.raises(ValueError):
        sources.new_release(repo, "2027-13")


def test_check_reports_status_and_sources_together(repo):
    sources.new_release(repo, "2027-02")
    write_status(repo / "config/releases/2027-02/status.csv",
                 [("launched", "2027-02-10", "annex_q", "")])
    problems = sources.check(repo, "2027-02", load_settings(repo))
    assert len(problems) == 1 and "annex_q" in problems[0]


# ---------------------------------------------------------------- orphan snapshots

def add_manifest_row(repo, rel, source_name):
    from pipeline import manifest
    manifest.append(repo, [{**dict.fromkeys(manifest.FIELDS, ""), "path": rel,
                            "source_name": source_name}])


def write_reference(path, rows):
    sources.write_csv(path, sources.REFERENCE_COLUMNS,
                      [{**dict.fromkeys(sources.REFERENCE_COLUMNS, ""), **r} for r in rows])


REF = {"name": "osm_copyright", "stage": "reference", "url": "https://www.openstreetmap.org/c",
       "kind": "html", "repeat": "no", "publisher": "OpenStreetMap Foundation"}


def test_reference_rows_need_a_publisher_that_gives_a_folder(tmp_path):
    path = tmp_path / "reference_sources.csv"
    for publisher, ok in [("OpenStreetMap Foundation", True), ("", False), (" -- ", False)]:
        write_reference(path, [{**REF, "publisher": publisher}])
        problems = sources.validate_sources(path, ["reference"], KINDS, sources.REFERENCE_COLUMNS)
        assert (problems == []) == ok, (publisher, problems)
        if not ok:
            assert "publisher" in problems[0]


def test_reference_list_needs_its_own_columns(tmp_path):
    path = tmp_path / "reference_sources.csv"
    write_sources(path, [{**GOOD, "stage": "reference"}])     # no publisher column
    assert "columns" in sources.validate_sources(path, ["reference"], KINDS,
                                                 sources.REFERENCE_COLUMNS)[0]


def test_publisher_folder():
    from pipeline.config import publisher_folder
    assert publisher_folder("OpenStreetMap Foundation") == "openstreetmap_foundation"
    assert publisher_folder("Land Transport Authority (LTA)") == "land_transport_authority_lta"
    with pytest.raises(ValueError):
        publisher_folder("()")


def test_check_reference_list(repo):
    write_reference(repo / "config/reference_sources.csv", [REF])
    assert sources.check(repo, "reference") == []
    add_manifest_row(repo, "data/raw/reference/x/gone_2026-11-06T0212.html", "gone")
    problems = sources.check(repo, "reference")
    assert len(problems) == 1 and "'gone'" in problems[0]


def test_moved_snapshot_is_not_an_orphan_of_its_old_list(repo):
    """A row moved to another list (a later row's notes start 'moved from <path>') stays in
    the append-only manifest but no longer needs a row in its old list."""
    from pipeline import manifest
    write_sources(repo / "config/policy_sources.csv",
                  [{"name": "grants", "stage": "policy", "kind": "html", "repeat": "no"}])
    write_reference(repo / "config/reference_sources.csv", [REF])
    old = "data/raw/hdb/policy/osm_copyright_2026-11-18T2339.html"
    add_manifest_row(repo, old, "osm_copyright")
    assert len(sources.check(repo, "policy")) == 1
    manifest.append(repo, [{**dict.fromkeys(manifest.FIELDS, ""), "source_name": "osm_copyright",
                            "path": "data/raw/reference/openstreetmap_foundation/"
                                    "osm_copyright_2026-11-18T2339.html",
                            "notes": f"moved from {old}: byte-identical copy"}])
    assert sources.check(repo, "policy") == []
    assert sources.check(repo, "reference") == []


def test_check_flags_snapshot_with_no_sources_row(repo):
    sources.new_release(repo, "2027-02")
    add_manifest_row(repo, "data/raw/hdb/2027-02/launch/annex_a_2027-02-10T0900.pdf", "annex_a")
    add_manifest_row(repo, "data/raw/hdb/2027-02/launch/press_release_2027-02-10T0900.html",
                     "press_release")
    problems = sources.check(repo, "2027-02")
    assert len(problems) == 1
    assert "annex_a_2027-02-10T0900.pdf" in problems[0] and "'annex_a'" in problems[0]


def test_check_orphans_are_scoped_to_their_list(repo):
    """A snapshot belongs to the list whose raw folder holds it."""
    sources.new_release(repo, "2027-02")
    sources.new_release(repo, "2027-06")
    add_manifest_row(repo, "data/raw/hdb/2027-06/launch/annex_a_2027-06-10T0900.pdf", "annex_a")
    assert sources.check(repo, "2027-02") == []
    assert len(sources.check(repo, "2027-06")) == 1
    write_sources(repo / "config/policy_sources.csv",
                  [{"name": "grants", "stage": "policy", "kind": "html", "repeat": "no"}])
    add_manifest_row(repo, "data/raw/hdb/policy/grants_2026-11-06T0212.pdf", "grants")
    add_manifest_row(repo, "data/raw/hdb/policy/income_ceilings_2026-11-06T0212.html",
                     "income_ceilings")
    problems = sources.check(repo, "policy")
    assert len(problems) == 1 and "'income_ceilings'" in problems[0]
