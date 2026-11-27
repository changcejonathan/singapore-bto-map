import shutil

import pytest
import yaml
from conftest import REPO

from pipeline import catalogue
from pipeline.sources import read_csv, write_csv

PLAN_SLOTS = {"project_roster", "supply_pricing", "hdb_resale_comparables", "subsidy_recovery",
              "site_plan", "site_location", "income_ceilings", "financing_rules",
              "classification_rules", "grant_tiers", "allocation_quotas", "application_rates",
              "preview_cards"}


@pytest.fixture
def cat(tmp_path):
    """A temp repo holding copies of the real catalogue files."""
    (tmp_path / "config").mkdir()
    for name in ("settings.yaml", "slots.yaml", "panel_facts.csv"):
        shutil.copy(REPO / "config" / name, tmp_path / "config" / name)
    return tmp_path


def edit_yaml(root, name, change):
    path = root / "config" / name
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(doc)
    path.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")


def edit_facts(root, change):
    path = catalogue.panel_facts_path(root)
    columns, rows = read_csv(path)
    rows = change(rows) or rows
    write_csv(path, columns, rows)


def problems_after(root, name, change):
    edit_yaml(root, name, change)
    return catalogue.validate(root)


def assert_one(problems, text):
    assert len(problems) == 1, problems
    assert text in problems[0], problems[0]


# ---------------------------------------------------------------- the real files

def test_real_catalogue_is_valid():
    assert catalogue.validate(REPO) == []


def test_real_catalogue_has_the_plans_13_slots():
    assert set(catalogue.load(REPO).slots) == PLAN_SLOTS


def test_real_required_slots_follow_the_plan():
    required = catalogue.load(REPO).settings["required_slots"]
    assert required["preview"] == ["preview_cards"]
    assert set(required["closed"]) - set(required["launched"]) == {"application_rates"}
    assert "application_rates" not in required["launched"]


def test_real_toggle_and_tier_rule():
    settings = catalogue.load(REPO).settings
    assert settings["toggle"]["launched_count"] == 3
    rule = settings["resale_tier_rule"]
    assert (rule["lease_tiers"], rule["min_n"], rule["window_months"]) == ([85, 75], 20, 12)


def test_real_cca_has_no_resale_mapping():
    entries = {e["flat_type"]: e for e in catalogue.load(REPO).settings["resale_flat_type_map"]}
    assert entries["Community Care Apartment"]["resale_flat_type"] is None
    assert entries["Community Care Apartment"]["blank_reason"]
    assert entries["2-room Flexi"]["resale_flat_type"] == "2 ROOM"
    assert entries["3Gen"]["resale_flat_type"] == "MULTI-GENERATION"


def test_flexi_variants_are_never_assigned_by_price():
    slot = catalogue.load(REPO).slots["supply_pricing"]
    assert not [r for r in slot["validation"] if r["rule"] in ("matches", "required_if")
                and "flat_variant" in (r.get("field"), r.get("target_part"), *r.get("fields", []))]
    assert not [r for r in slot["validation"] if r.get("target_part") == "flexi_lease_table"]
    assert {p["part"]: p["role"] for p in slot["signature"]}["flexi_lease_table"] == "logged_only"
    assert "floor_area_sqm" in next(r for r in slot["validation"] if r["rule"] == "unique_key")["fields"]


def test_every_extracted_slot_has_a_primary_part():
    for name, slot in catalogue.load(REPO).slots.items():
        if slot["source"] == "extracted":
            assert any(p["role"] == "primary" for p in slot["signature"]), name


# ---------------------------------------------------------------- slots.yaml

def test_missing_slots_file(cat):
    (cat / "config" / "slots.yaml").unlink()
    assert_one(catalogue.validate(cat), "missing")


def test_load_raises_with_every_problem(cat):
    def change(doc):
        doc["slots"]["site_plan"]["source"] = "guessed"
        doc["slots"]["site_plan"]["domain"] = "elsewhere"
    edit_yaml(cat, "slots.yaml", change)
    with pytest.raises(catalogue.CatalogueError) as e:
        catalogue.load(cat)
    assert "source 'guessed'" in str(e.value) and "domain 'elsewhere'" in str(e.value)


def test_slot_missing_key(cat):
    problems = problems_after(cat, "slots.yaml", lambda d: d["slots"]["grant_tiers"].pop("record"))
    assert_one(problems, "grant_tiers: missing 'record'")


def test_unknown_field_type(cat):
    def change(doc):
        doc["slots"]["supply_pricing"]["schema"]["units"]["type"] = "integer"
    assert_one(problems_after(cat, "slots.yaml", change), "type 'integer' not in types")


def test_unknown_unit(cat):
    def change(doc):
        doc["slots"]["supply_pricing"]["schema"]["price_min"]["unit"] = "usd"
    assert_one(problems_after(cat, "slots.yaml", change), "unit 'usd' not in units")


def test_required_must_be_bool(cat):
    def change(doc):
        doc["slots"]["supply_pricing"]["schema"]["units"]["required"] = "yes"
    assert_one(problems_after(cat, "slots.yaml", change), "required must be true or false")


def test_enum_needs_allowed(cat):
    def change(doc):
        doc["slots"]["project_roster"]["schema"]["classification"].pop("allowed")
    assert_one(problems_after(cat, "slots.yaml", change), "enum needs a non-empty allowed list")


def test_allowed_only_on_enums(cat):
    def change(doc):
        doc["slots"]["project_roster"]["schema"]["town"]["allowed"] = ["Bishan"]
    assert_one(problems_after(cat, "slots.yaml", change), "allowed is only for enum fields")


def test_extracted_slot_needs_signature(cat):
    def change(doc):
        doc["slots"]["income_ceilings"]["signature"] = []
    assert_one(problems_after(cat, "slots.yaml", change), "extracted slot has no signature")


def test_keyed_slot_must_not_have_signature(cat):
    def change(doc):
        doc["slots"]["site_plan"]["signature"] = [
            {"part": "x", "role": "primary", "document": "site_plan", "kind": "text", "pattern": "SITE PLAN"}]
    assert_one(problems_after(cat, "slots.yaml", change), "keyed slot must have no signature")


def test_bad_signature_regex(cat):
    def change(doc):
        doc["slots"]["subsidy_recovery"]["signature"][0]["title"] = "Table (\\d+"
    assert_one(problems_after(cat, "slots.yaml", change), "bad regex")


def test_signature_part_needs_a_locator(cat):
    def change(doc):
        part = doc["slots"]["subsidy_recovery"]["signature"][0]
        del part["title"], part["columns"]
    assert_one(problems_after(cat, "slots.yaml", change), "needs one of")


def test_signature_part_unknown_role_and_kind(cat):
    def change(doc):
        part = doc["slots"]["subsidy_recovery"]["signature"][0]
        part["role"], part["kind"] = "main", "xlsx"
    problems = problems_after(cat, "slots.yaml", change)
    assert len(problems) == 2 and "role 'main'" in problems[0] and "kind 'xlsx'" in problems[1]


def test_duplicate_part_name(cat):
    def change(doc):
        sig = doc["slots"]["subsidy_recovery"]["signature"]
        sig[1]["part"] = sig[0]["part"]
    assert_one(problems_after(cat, "slots.yaml", change), "duplicate part name")


def test_unknown_rule(cat):
    def change(doc):
        doc["slots"]["grant_tiers"]["validation"].append({"rule": "looks_right", "field": "amount_sgd"})
    assert_one(problems_after(cat, "slots.yaml", change), "unknown rule")


def test_rule_missing_param(cat):
    def change(doc):
        doc["slots"]["grant_tiers"]["validation"].append({"rule": "range", "field": "amount_sgd", "min": 0})
    assert_one(problems_after(cat, "slots.yaml", change), "missing 'max'")


def test_rule_names_unknown_field(cat):
    def change(doc):
        doc["slots"]["grant_tiers"]["validation"].append({"rule": "positive_int", "field": "grant"})
    assert_one(problems_after(cat, "slots.yaml", change), "no field 'grant' in this slot")


def test_rule_unknown_target_slot(cat):
    def change(doc):
        rule = doc["slots"]["site_plan"]["validation"][-1]
        rule["target_slot"] = "annex_a"
    assert_one(problems_after(cat, "slots.yaml", change), "no slot 'annex_a'")


def test_rule_unknown_target_field(cat):
    def change(doc):
        rule = doc["slots"]["site_plan"]["validation"][-1]
        rule["target_field"] = "unit_count"
    assert_one(problems_after(cat, "slots.yaml", change), "no field 'unit_count' in slot supply_pricing")


def test_rule_unknown_target_part(cat):
    def change(doc):
        for rule in doc["slots"]["hdb_resale_comparables"]["validation"]:
            if rule["rule"] == "matches":
                rule["target_part"] = "annex_a_page_5"
    assert_one(problems_after(cat, "slots.yaml", change), "no signature part 'annex_a_page_5'")


def test_range_min_above_max(cat):
    def change(doc):
        doc["slots"]["grant_tiers"]["validation"].append(
            {"rule": "range", "field": "amount_sgd", "min": 10, "max": 1})
    assert_one(problems_after(cat, "slots.yaml", change), "min 10 > max 1")


def test_table_key_not_in_columns(cat):
    def change(doc):
        doc["tables"]["projects"]["key"] = ["project_code"]
    assert_one(problems_after(cat, "slots.yaml", change), "key column 'project_code' not in columns")


def test_table_unknown_group(cat):
    def change(doc):
        doc["tables"]["walk_to_mrt"]["group"] = "extras"
    assert_one(problems_after(cat, "slots.yaml", change), "group 'extras'")


# ---------------------------------------------------------------- settings.yaml

def test_required_slots_unknown_slot(cat):
    def change(doc):
        doc["required_slots"]["preview"].append("preview_photos")
    assert_one(problems_after(cat, "settings.yaml", change), "unknown slot 'preview_photos'")


def test_required_slots_must_cover_every_state(cat):
    problems = problems_after(cat, "settings.yaml", lambda d: d["required_slots"].pop("preview"))
    assert_one(problems, "required_slots: states")


def test_closed_must_include_launched(cat):
    def change(doc):
        doc["required_slots"]["closed"].remove("site_location")
    assert_one(problems_after(cat, "settings.yaml", change), "closed must include every launched slot")


def test_logged_missing_must_be_required(cat):
    def change(doc):
        doc["may_be_logged_missing"]["preview_cards"] = ["closed"]
    assert_one(problems_after(cat, "settings.yaml", change), "preview_cards is not required in closed")


def test_toggle_count_positive(cat):
    def change(doc):
        doc["toggle"]["launched_count"] = 0
    assert_one(problems_after(cat, "settings.yaml", change), "launched_count")


def test_lease_tiers_must_decrease(cat):
    def change(doc):
        doc["resale_tier_rule"]["lease_tiers"] = [75, 85]
    assert_one(problems_after(cat, "settings.yaml", change), "strictly decreasing")


def test_warn_share_must_be_a_fraction(cat):
    def change(doc):
        doc["resale_tier_rule"]["warn_share"] = "a third"
    assert_one(problems_after(cat, "settings.yaml", change), "warn_share")


def test_flat_type_map_must_cover_every_flat_type(cat):
    def change(doc):
        doc["resale_flat_type_map"] = [e for e in doc["resale_flat_type_map"] if e["flat_type"] != "3Gen"]
    assert_one(problems_after(cat, "settings.yaml", change), "covers")


def test_null_mapping_needs_a_reason(cat):
    def change(doc):
        for e in doc["resale_flat_type_map"]:
            e.pop("blank_reason", None)
    assert_one(problems_after(cat, "settings.yaml", change), "no blank_reason")


# ---------------------------------------------------------------- panel_facts.csv

def set_fact(field, value, fact_id="units"):
    def change(rows):
        for r in rows:
            if r["fact_id"] == fact_id:
                r[field] = value
    return change


def test_panel_fact_unknown_table(cat):
    edit_facts(cat, set_fact("source_table", "annex_a"))
    assert_one(catalogue.validate(cat), "unknown source_table 'annex_a'")


def test_panel_fact_unknown_field(cat):
    edit_facts(cat, set_fact("source_field", "units;unit_total"))
    assert_one(catalogue.validate(cat), "flat_types has no column 'unit_total'")


def test_panel_fact_unknown_state(cat):
    edit_facts(cat, set_fact("states", "launched;archived"))
    assert_one(catalogue.validate(cat), "unknown state 'archived'")


def test_panel_fact_needs_states(cat):
    edit_facts(cat, set_fact("states", ""))
    assert_one(catalogue.validate(cat), "no states")


def test_panel_fact_unknown_format(cat):
    edit_facts(cat, set_fact("format", "stars"))
    assert_one(catalogue.validate(cat), "format 'stars'")


def test_panel_fact_unknown_units(cat):
    edit_facts(cat, set_fact("units", "flats"))
    assert_one(catalogue.validate(cat), "units 'flats'")


def test_panel_fact_duplicate_id(cat):
    edit_facts(cat, lambda rows: rows + [dict(rows[0])])
    assert_one(catalogue.validate(cat), "duplicate fact_id")


def test_panel_facts_wrong_columns(cat):
    path = catalogue.panel_facts_path(cat)
    write_csv(path, ["fact_id", "label"], [])
    assert_one(catalogue.validate(cat), "columns are")


@pytest.mark.parametrize("value", ["", "approved", "yes", "Not approved"])
def test_panel_fact_approval_must_be_stated(cat, value):
    edit_facts(cat, set_fact("approval", value))
    assert_one(catalogue.validate(cat), "approval")


def test_ui_text_has_no_source_but_needs_wording(cat):
    edit_facts(cat, set_fact("source_table", "flat_types", fact_id="page_title"))
    assert_one(catalogue.validate(cat), "ui_text rows have no source_table")
    edit_facts(cat, set_fact("source_table", "", fact_id="page_title"))
    edit_facts(cat, set_fact("wording", "", fact_id="page_title"))
    assert_one(catalogue.validate(cat), "ui_text row without wording")


@pytest.mark.parametrize("wording", ["Flats {Bad} here", "a => b || c", "a {b"])
def test_wording_placeholders_and_value_maps_are_checked(cat, wording):
    edit_facts(cat, set_fact("wording", wording))
    assert_one(catalogue.validate(cat), "wording")


def test_wording_parts():
    assert catalogue.wording_parts("{n} sales") == "{n} sales"
    assert catalogue.wording_parts("a => A || b => B {x}") == {"a": "A", "b": "B {x}"}


# ---------------------------------------------------------------- curated files

def test_real_curated_files_have_their_table_headers():
    """The headers match slots.yaml; rows are keyed by the user (2026-11 since block 4c)."""
    tables = catalogue.load(REPO).tables
    for name in ("site_plan_units", "site_locations"):
        columns, _ = read_csv(catalogue.curated_path(REPO, name))
        assert columns == tables[name]["columns"]


def test_curated_files_are_keyed_by_release_and_project_name():
    tables = catalogue.load(REPO).tables
    for name in ("site_plan_units", "site_locations"):
        assert tables[name]["key"][:2] == ["release", "project_name"]
        assert "project_id" not in tables[name]["columns"]


@pytest.mark.parametrize("field", ["bounding_roads", "plan_ref"])
def test_per_project_site_plan_fields_live_in_site_locations(field):
    cat_ = catalogue.load(REPO)
    assert field in cat_.tables["site_locations"]["columns"]
    assert field not in cat_.tables["site_plan_units"]["columns"]
    assert field in cat_.slots["site_location"]["schema"]
    assert field not in cat_.slots["site_plan"]["schema"]


def test_keyed_names_must_match_the_roster():
    slots = catalogue.load(REPO).slots
    for name in ("site_plan", "site_location"):
        rules = [r for r in slots[name]["validation"] if r["rule"] == "references"]
        assert rules and rules[0]["target_slot"] == "project_roster", name


def test_curated_header_mismatch(cat):
    path = catalogue.curated_path(cat, "site_plan_units")
    path.parent.mkdir(parents=True)
    write_csv(path, ["project_id", "block", "units"], [])
    assert_one(catalogue.validate(cat), "site_plan_units.csv: columns are")


def test_missing_curated_file_is_not_a_problem(cat):
    assert not catalogue.curated_path(cat, "site_locations").exists()
    assert catalogue.validate(cat) == []


# ---------------------------------------------------------------- documents: and after_part (block 4)

def test_document_role_needs_a_known_stage(cat):
    assert_one(problems_after(cat, "slots.yaml",
                              lambda d: d["documents"]["admin_annex"].update(stage="annexes")),
               "stage 'annexes' not in settings.yaml stages")


def test_document_role_needs_a_valid_regex(cat):
    assert_one(problems_after(cat, "slots.yaml",
                              lambda d: d["documents"]["admin_annex"].update(first_page="(")),
               "bad regex")


def test_documents_section_is_required(cat):
    assert_one(problems_after(cat, "slots.yaml", lambda d: d.pop("documents")),
               "missing top-level key 'documents'")


def test_after_part_must_name_an_earlier_part(cat):
    def change(d):
        parts = d["slots"]["income_ceilings"]["signature"]
        next(p for p in parts if p["part"] == "extended_family_note")["after_part"] = "nope"
    assert_one(problems_after(cat, "slots.yaml", change), "after_part 'nope' is not an earlier part")


def test_income_ceiling_parts_name_the_role_not_a_letter():
    parts = catalogue.load(REPO).slots["income_ceilings"]["signature"]
    annex = [p for p in parts if p["part"] in ("ceiling_table", "extended_family_note")]
    assert {p["document"] for p in annex} == {"admin_annex"}
    assert "B" not in annex[0]["title"].split(":")[0].replace("BTO", "")
