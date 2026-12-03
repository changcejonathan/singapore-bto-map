# Schema

The tables the pipeline builds. Column lists and keys are defined in `config/slots.yaml`
(`tables:`), and `pipeline/catalogue.py` checks them. This page explains them. Evidence:
`docs/slot_survey.md`. A blank value always means "not stated by any source" and is logged.
It's never 0 and never a guess.

**Column types.** Each column's type is declared once in `config/slots.yaml`: by the slot
schemas that hold a field of that name, or, for a column no slot declares (the derived tables'
computed figures: `resale_levels` n, median, q1, q3, min, max, comparable_k, comparable_min,
comparable_max, ref_n, ref_median, ref_median_lease_years; `walk_to_mrt` walk_minutes,
walk_metres, start_gap_m), by the table's own `types:` map. A field the slots declare numeric
in one slot and not in another, or a table type that repeats a slot's, fails the catalogue
check. `build-site` writes int and decimal columns as JSON numbers and stops on a value that
isn't one; text columns (e.g. `est_wait_months`, floor areas) stay as printed. A panel fact of
one field with a numeric format must sit on an int or decimal column (user, 2026-11-29, panel
gap G1).

**Project ID.** `<release>_<TOWN>_<n>`, e.g. `2026-06_BUKIT-MERAH_1`. TOWN is the press release
town, upper-cased with spaces as hyphens. n counts projects within that town in order of first
appearance in Annex A's supply table. The ID is assigned at preview when a preview is captured
and kept at launch, or assigned at launch otherwise. Town is the only key shared by preview,
launch and rates.

## Release tables (`data/processed/`, one set per release)

| Table | Key | Columns |
|---|---|---|
| `releases` | release | label, state, launch_date (from status.csv), release_total_units (press release lead), rates_status (`final`, `provisional`, `unpublished`) |
| `preview` | release, preview_seq | project_id, town, project_name, flat_types, approx_units, approx_location_note, captured_on, source_ref |
| `projects` | project_id | release, town, project_name, classification, subsidy_recovery_status, subsidy_recovery_pct, name_markers, source_ref |
| `flat_types` | project_id, flat_type, flat_variant, floor_area_sqm | flat_type_printed, lease_years, units, floor_area_sqm (+ _min/_max), internal_floor_area_sqm (+ _min/_max), price_min, price_max, est_wait_months, white_option, white_price_reduction_sgd, source_ref |
| `hdb_resale_comparables` | project_id, flat_type | no_comparables, resale_price_min/max, resale_floor_area_sqm, comparable_lease_note, comparable_remaining_lease_years, source_ref |
| `application_rates` | release, as_at, section, town, flat_type_printed, applicant_group | final, projects_printed, units, applicants, rate, is_median, source_ref |

`application_rates.applicant_group` is blank only in the Community Care Apartments section,
whose rate column has no group label (2026-11; block 4 D3, user 2026-11-06). Everywhere else
it's required (slots.yaml rule `required_unless`).

**How application rates are read (block 4b).** `run` reads every rate-page snapshot in
`data/raw/hdb/<release>/rates/` (HTML only where a PDF print was saved with it), each on its
own:
- the page's lines give each section heading, then its "Number of Applications Received as
  at <date>" line, then its table; all sections must print the same date (`as_at`);
- `final` is true when the page prints "The Number of Applications Received is as at 11:59pm
  on <date>" (whose date must equal `as_at`), false when it prints "the next and final update
  … will be on <date>"; a page with both or neither fails;
- the town cell is split into town and projects by `town_separator` (`- ` in 2026-02, `▪`
  later), and every project must be in the roster with that town and class;
- MEDIAN rows have no town, units or applicants (`is_median` true).

Snapshots with the same `as_at` follow the D4 rule (user, 2026-11-06): provisional pages keep
the latest snapshot and log the others as superseded (HDB updates three times a day); final
pages must print the same figures in every snapshot, or the run fails and asks. Different
`as_at` dates are all kept. The raw files keep the full history.

The site data holds one date only (user, 2026-11-29, panel gap G3): `build-site` writes a closed
release's final rows, or a launched release's newest `as_at`, and the earlier dates stay in
this table and the frozen copy. It checks each release's site data has exactly one `as_at` (a
launched release may have none yet), every row final when closed and none when launched.
Rates logged as unpublished stop the build until the page's handling of that case is decided.

`units` is checked against `supply_pricing` (rule `units_match_supply`): summed over the
projects the row names and its pooled flat types (`5-Room/ 3Gen` = 5-room + 3Gen; the 2-Room
Flexi section = every 2-room Flexi variant and lease; CCA = Community Care Apartment), and
every supply project × flat type must be in exactly one row per `as_at`. The interim CSV
carries `project_names` for this; the table doesn't.

## Policy tables (`data/processed/policy/`, versioned)

| Table | Key | Columns |
|---|---|---|
| `policy_registry` | policy_id (e.g. `INCOME_CEILINGS_2026-08`) | domain, effective_from, superseded_by, source_name, source_file, source_url, retrieved_at, notes |
| `income_ceilings` | policy_id, category | ceiling_sgd, extended_family_ceiling_sgd, family_nucleus_ceiling_sgd, source_ref |
| `financing_rules` | policy_id, rule_id, flat_category | value, value_unit, quote, source_ref |
| `classification_rules` | policy_id, classification | mop_years, subsidy_recovery (`none`/`per_project`), whole_flat_rental, quote, source_ref |
| `grant_tiers` | policy_id, scheme, band_seq | income_basis, income_min_sgd, income_max_sgd, amount_sgd, quote, source_ref |
| `allocation_quotas` | policy_id, classification, flat_type_group, applicant_group, scheme | share_pct (blank for NA), min_units, quote, source_ref |

`allocation_quotas.scheme` is the table's sub-column label, verbatim, with one exception: the
seniors' rows use `All`, because the seniors' sentence ("Seniors have at least 40% or 100 units,
whichever is higher, …") names no scheme (user, 2026-11-06). It's the only non-verbatim scheme
value. The SPS / FCS (Proximity) split within the seniors' quota isn't keyed.

**How policy values are filled (scope change for block 4, user, 2026-11-06).**
`classification_rules`, `financing_rules`, `grant_tiers` and `allocation_quotas` are keyed by
hand, not extracted: one row per value in `data/curated/<table>_entries.csv`, each with a
`source_ref` (the snapshot file name, then page, table or paragraph) and a `quote` (the source
sentence, or the printed table row with cells ' | '-separated, verbatim). They're validated by
the same slots.yaml rules as before, and `quote_in_source` checks every quote against the
snapshot its `source_ref` names. Their slots are `source: keyed` with no signature; where each
value is printed is recorded as comments in slots.yaml and in `docs/slot_survey.md` sections 8
to 11. `income_ceilings` stays extracted from each release's administrative annex.

`effective_from` is filled only from a captured source that states it, and is otherwise blank
with a note. EHG tiers: blank, because "Aug 2024" appears only in the PDF's file name.
Income ceilings revised in 2026: HFE letter applications on or after 24 August 2026
(`income_ceilings_announcement`, para 3, and its Annex B).

Annex B prints income ceilings per project. Extraction checks that every project in a release
shows the same value per category, and stores one row per category per version.

**Finding the administrative annex (block 4).** slots.yaml has a `documents:` section that
names documents by what they say, never by HDB's letter. `admin_annex` is the one launch
snapshot whose first page matches `ADMINISTRATIVE DETAILS FOR <MONTH> <YYYY> BUILD-TO-ORDER
(BTO)`; none or several fails the run. The income-ceiling table title accepts any table letter.

**Income-ceiling versions** (`python -m pipeline policy`). Releases are taken in order. A
release joins the previous release's version when every category both print has the same
ceiling and the note's two figures are equal; otherwise it starts a new version. A release
that prints a category the version lacks, with everything else equal, stops the build for a
decision, unless `config/settings.yaml` `income_ceiling_additions` records one (version's first
release, category, the release it's added from, who decided and the source note). An addition
also needs every release already in the version to offer no flat of that category in its
`supply_pricing`, which is why its column printed blank; only categories that are also flat
types by name (3-room, 4-room, 5-room, 3Gen) can be checked this way. The added row's
`source_ref` cites the release that printed it. Recorded so far: 3Gen added to
`INCOME_CEILINGS_2026-02` from 2026-06 (user, 2026-11-06). `policy_id` is
`INCOME_CEILINGS_<YYYY-MM>`: the month a captured source says the values took effect, or else
the first release that printed them (the registry notes say which). The 22 August 2026
announcement's Table A1 is a cross-check: a version equal to its Revised row and note takes
`effective_from` 2026-08-24.

**Keyed-version dates (block 4 D2).** `effective_from` and `superseded_by` for the four keyed
domains come from `data/curated/policy_versions.csv`, one row per keyed `policy_id`. A filled
`effective_from` (`YYYY-MM-DD`, or `YYYY-MM` where the source names only a sales exercise)
needs a `quote` that states it, checked by quote_in_source. Income-ceiling versions are never
listed there.

**quote_in_source.** `source_ref` starts with a snapshot file name that has a manifest row,
then where in it (`p<N>` narrows a PDF to those pages; HTML labels are recorded but not used
to narrow). The quote is split on ' | ' and each piece must appear in that text in order.
Whitespace is collapsed (and, if that fails, ignored, because PDF text breaks words across
lines), and curly and straight quote marks compare equal. Nothing else is loosened. Order is
checked, but position isn't, so a quote should start with something unique to its cell
(for example the column's own heading).

**`python -m pipeline policy` exit codes.** 0: complete. 1: a check failed, and
`data/processed/policy/` isn't written. 2: nothing failed but inputs are pending (an empty
keyed file, a mapping row without a policy_id or not yet confirmed). The tables that could
be built are written.

## Curated files (`data/curated/`, keyed or confirmed by hand)

The two hand-keyed site files are keyed by release + project_name, because project IDs don't
exist until the roster is extracted. The pipeline resolves each row's project_id from the roster and
fails on any name that doesn't match it exactly.

| File | Key | Columns |
|---|---|---|
| `site_locations.csv` | release, project_name | lat, lon, location_method, osm_id (`way/<id>` or `relation/<id>`), outline_method, osm_snapshot (the `data/raw/osm/<release>/` snapshot the outline is read from; pins it), bounding_roads (from the site plan, `\|`-separated with no spaces, e.g. `Bayshore Drive\|Bayshore Walk`; split on `\|` and trimmed by `pipeline/sites.py`), road_check_exceptions (keyed by the user: `road=reason` parts, `\|`-separated, for bounding roads reviewed on the check map; each road must be in bounding_roads; such a road's check reports `exception`, never `pass`), plan_ref (code printed on the site plan), confirmed_by, confirmed_on, notes |
| `site_plan_units.csv` | release, project_name, block, tenure, flat_type, flat_variant | storeys (text as printed, e.g. `26/30`; checked against `^\d+(/\d+)?$`), units, source_ref |

`site_plan_units` (user decisions, 2026-11-06): `flat_type` uses the normalised vocabulary for
every row, not the plan's label: the plan's "4 Room" is `4-room`, "2-Room Flexi (Rental)" is
`2-room Flexi` with tenure `rental`, and rental "2 Room" / "1 Room" are `2-room` / `1-room`.
It's required for `home_ownership` rows (a supply_pricing flat type) and may be blank for
rental rows where the plan prints no flat type (Chencharu Acres). `flat_variant` stays as
printed (`Type 1` / `Type 2`). `run` validates the release's rows by the site_plan rules, so
the slot counts as filled only when they pass.
| `policy_mapping.csv` | release, domain | policy_id, checked_against (the release's annex reference), exception_note (only with a captured, cited source), checked_on |
| `policy_versions.csv` | policy_id | domain, effective_from, superseded_by, quote, source_ref, notes (keyed domains only) |
| `classification_rules_entries.csv` | policy_id, classification | mop_years, subsidy_recovery, whole_flat_rental, quote, source_ref |
| `financing_rules_entries.csv` | policy_id, rule_id, flat_category | value, value_unit, quote, source_ref |
| `grant_tiers_entries.csv` | policy_id, scheme, band_seq | income_basis, income_min_sgd, income_max_sgd, amount_sgd, quote, source_ref |
| `allocation_quotas_entries.csv` | policy_id, classification, flat_type_group, applicant_group, scheme | share_pct, min_units, quote, source_ref |
| `preview_entries.csv` | release, preview_seq | town, project_name, flat_types, approx_units, approx_location_note, captured_on, source_ref |

**policy_mapping rows.** One per launched or closed release and domain. `domain` is the slot
name (`income_ceilings`, `financing_rules`, `classification_rules`, `grant_tiers`,
`allocation_quotas`). An `exception_note` must cite a captured snapshot by file name.
`checked_on` is filled when the user confirms the row, and a blank one leaves the build
pending. What the pipeline checks itself:

- income ceilings: the release's annex values equal the version;
- financing rules: every figure of the version is printed on the annex pages named in
  `checked_against`;
- classification rules: the press release's MOP sentence (Plus and Prime) equals the
  version.

The annexes print no EHG bands or quota shares, so for `grant_tiers` and
`allocation_quotas` the check is done by reading the release's documents that `checked_against`
names.

**Corroboration standard for keyed policy (user, 2026-11-06).** A keyed version is mapped to a
release when that release's own documents corroborate it, even partly. Corroboration needn't
cover every value; `checked_against` records its extent: which figures the release's documents
print, where, and what they don't cover. A version is not refused for a release just because it
was captured later, when nothing captured shows the release's values differed.

## Release config (`config/releases/<release>/`)

`missing_slots.csv` (block 4, stage c): slot, reason, learnings_ref, logged_on. It lists the
required slots this release is allowed to close without (settings.yaml `may_be_logged_missing`),
each with its reason in LEARNINGS.md. The required-slot check reads it. A missing slot that
isn't listed means the release isn't ready for the site build (`run` exit 2), and a real
failure is exit 1.

**The required-slot check (block 4c, `pipeline/required.py`).** `run` takes the release's
current state from the last row of `status.csv` (`pipeline/state.py`) and judges each slot
settings.yaml `required_slots` lists for that state, writing
`data/interim/<release>/required_slots.csv` (state, slot, status, detail; status `filled`,
`missing` or `logged_missing`). A slot is filled when:

- project_roster, supply_pricing, hdb_resale_comparables, subsidy_recovery: run extracted it;
- income_ceilings, financing_rules, classification_rules: the release's `policy_mapping` row
  names a version and is confirmed (`checked_on`), and that version is in
  `data/processed/policy/`; income_ceilings must also be extracted from the release's annex;
- application_rates: a final rate page was read (provisional rates don't fill it);
- site_plan: every roster project has rows in `site_plan_units.csv`, and the release's rows
  pass the site_plan rules (a failure there is exit 1);
- site_location: every roster project has lat, lon, osm_id, outline_method and osm_snapshot in
  `site_locations.csv`, and confirmed_by and confirmed_on are filled (block 5, user
  2026-11-06). `python -m pipeline locate <release>` proposes the values and never confirms;
  the point and outline checks run in run's derived stage.

A `missing_slots.csv` row must name a slot `may_be_logged_missing` allows in the current
state, give a reason, a `learnings_ref` that appears in LEARNINGS.md, and `logged_on`
(YYYY-MM-DD); a listed slot that is in fact filled, or isn't required in this state, fails.

`run` exit codes: 0 ready for site build; 1 a check failed (`data/processed/<release>/` not
written); 2 every check passed and the tables are written, but a required slot is missing:
not ready for site build (block 4 D1).

**Release-state values (block 4c).** `releases.rates_status` is `final` when a final rate page
was read, `provisional` when only provisional ones were, `unpublished` when `missing_slots.csv`
logs application_rates, else blank. A final page's `as_at` must equal status.csv's `closed`
date. `projects.subsidy_recovery_status` is the mapped `classification_rules` version's
`subsidy_recovery` for the project's classification, and must be `per_project` exactly where
press release Table 2 prints a percentage; it's blank (with a note) while that mapping isn't
confirmed. The project's `source_ref` then names the version (`classification_rules
CLASSIFICATION_RULES_2024-10`). MOP is never stored: `pipeline/policy/lookup.py`
`mop_years(root, release, classification)` reads it through the confirmed mapping.

## Derived tables (`data/processed/derived/<release>/`, recomputable)

| Table | Key | Columns |
|---|---|---|
| `resale_levels` | project_id, flat_type | resale_town, resale_flat_type, tier (`85+`, `75+`, `reference`, `none`, blank for CCA), window_start, window_end, n, median, q1, q3, min, max (85+ and 75+ only), comparable_k, comparable_min, comparable_max (reference and none), ref_n, ref_median, ref_median_lease_years (reference only), blank_reason, note, source_ref |
| `walk_to_mrt` | project_id | station_name, exit_code, walk_minutes, walk_metres, start_point (`site_point`), start_point_basis (the site point's `location_method` plus `_v3` under point rule v3: `osm_outline_centroid_v3`, `osm_outline_inside_point_v3`; or `manual`), start_gap_m, route_source, source_ref |
| `site_outlines` | project_id | outline (GeoJSON Polygon or MultiPolygon), outline_method, osm_id, source_ref |

`run` builds them as stage 5 (`pipeline/derived/stage.py`) once every launch check passes.
Every row's `source_ref` names the snapshot it was computed from: the resale CSV, the MRT exits
file plus the OSM walking-network and barrier snapshots, or the OSM outline snapshot.
`data/interim/<release>/derived_inputs.csv` lists the inputs with their sha256.

- **Resale window:** the 12 full months before the launch month (status.csv `launched`
  date). The window's last month needs at least 80% of the median monthly count of the 11
  months before it, or the run stops (user, 2026-11-06). A town in neither the dataset nor
  settings.yaml `towns_without_resale_data` fails as a possible name mismatch.
- **Site point (rule v3, user, 2026-11-09):** taken from the OSM outline alone: its
  area-weighted centre (`osm_outline_centroid`), or, where that falls outside a concave
  outline, the point inside it farthest from its edges (`osm_outline_inside_point`). Settings:
  `site_point_rule`.
- **Walk:** from the site point (user, 2026-11-06), the shortest path over the pinned OSM
  walking network at 80 m a minute, with the straight start and end gaps added back. A start
  gap over 100 m is a REVIEW note in the run report and on the check map; the figure is never
  changed. Each walk must not cross an expressway or water without a mapped bridge or tunnel
  in the pinned `osm_walk_barriers` snapshot.
- **Site location checks in run:** the site_location slot rules on the curated rows with their
  outlines (confirmation is left to the required-slot check), the point inside the outline,
  the point still equal to rule v3's (unless `location_method` is `manual`), and every keyed
  bounding road within 50 m of the outline edge.

**Golden freeze** (`python -m pipeline freeze <release>`, `pipeline/freeze.py`). Only a closed
release whose `run` exits 0. It copies the release tables to `data/processed/frozen/<release>/
tables/`, the derived tables to `derived/`, and `derived_inputs.csv` to `inputs.csv`, and it
never overwrites. From then on the release reads the pinned snapshots, never the newest, and
every `run` compares its rebuild with the frozen files byte for byte. A
difference, or an input that isn't pinned, fails the run.

Amenities come later, as their own derived table, without changing these.

## Site inputs (`data/processed/site_inputs/`, tracked)

The data.gov.sg-derived files `build-site` reads, kept in git so a fresh clone builds the site
without `data/raw/` (`pipeline/site_inputs.py`, user 2026-11-26).

| File | Key | Columns |
|---|---|---|
| `mrt_exits.csv` | station_name, exit_code | lon, lat, source_ref (the exits file the walks read; MRT stations only) |
| `planning_areas.json` | name | source_ref, outline (MultiPolygon, 4 decimals, exteriors clockwise) |
| `dataset_names.csv` | source_name | dataset_id, dataset_name, source_ref (the latest `datagovsg_metadata` snapshot of the dataset) |
| `inputs.csv` | file, path | sha256 (the raw snapshot each file was derived from) |

`build-site` derives each file again when its raw input is present and rewrites it only if it
changed; otherwise it reads the tracked copy. Every `inputs.csv` sha256 must equal its manifest
row's.

## Where the settled decisions land

- **CCAs** are their own `flat_types` rows: flat_type `Community Care Apartment`,
  flat_type_printed `CCA (40-yr Lease)`, lease_years 40. They get no resale mapping:
  `resale_levels.blank_reason` is filled and the level is blank.
- **A stated reason replaces the resale level** (user, 2026-11-29, panel gap G2): the panel
  shows only `blank_reason` where it's filled. `build-site` checks such a row has tier `none`
  (or blank, CCA), comparable_k 0 (or blank, CCA) and every level figure blank, so a reason
  never hides figures.
- **White flats** are an option on the base 3-, 4- and 5-room rows (decided 2026-11-06,
  replacing "own flat-type rows"): `white_option = true`, with `white_price_reduction_sgd`
  copied from Annex A's note. No price is computed and no units are split. Resale uses the base
  type.
- **Variants** are `flat_variant`, filled only where the Annex A supply row prints one in HDB's
  words (so far `with balcony`, 4-room, Toa Payoh Hillside). 2-room Flexi rows aren't labelled
  Type 1/Type 2 by price matching: `flat_variant` stays blank and the rows are told apart by
  their printed floor area, which is part of the key. Resale uses the base type.
- **Nov 2026 transition:** its `income_ceilings` mapping row records Annex B's ceilings, with an
  exception_note citing HDB's 22 August 2026 announcement (para 3 and Annex B: households are
  assessed under the revised ceiling if they apply for an HFE letter on or after 24 August
  2026). No launch document states this.
- **Floor areas** are stored as printed text plus integer min/max (`38 - 40` → 38, 40).
- **Rental is excluded from unit checks.** `site_plan_units.tenure = rental` rows are kept but
  never summed against Annex A. 2-room Flexi and 4-room are each compared as one total. The
  rule is `sums_match` (user, 2026-11-06): plan units and Annex A units are each summed per
  project × flat type and must be equal both ways, for every project that has plan rows
  (projects without rows are the required-slot check's "missing").
- **MOP is looked up through classification:** `projects.classification` → `policy_mapping`
  (release, `classification_rules`) → `classification_rules.mop_years`. It's never stored per
  project. The press release MOP sentence is a cross-check only.
- **Subsidy recovery** stays per project: `subsidy_recovery_pct` comes from press release
  Table 2 for Plus and Prime. For Standard, `subsidy_recovery_status = none` (from
  `classification_rules`) and the percentage is blank.
- **Resale mapping** follows the PoC (`settings.yaml resale_flat_type_map`): 2-room Flexi → 2
  ROOM (noted "All 2-room resale flats, not only Flexi"), 3Gen → MULTI-GENERATION, same town,
  tier rule in `resale_tier_rule`. Towns with no resale data (Tengah) get tier `none` with the
  reason logged.
- **Extra price tables are logged only:** prices without floor finishes and 2-room Flexi short
  leases are recorded in the extraction log and never become rows. The CCA lease ladder is
  logged as present, not parsed (user, 2026-11-06), and so is any logged-only table that
  breaks on a format change.
