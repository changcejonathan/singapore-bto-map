# Project panel inventory

> **Since the redesign (2026-12-03):** this inventory describes the panel *before* the
> reorganisation. Where each section's items now live:
>
> | Old section | Now |
> |---|---|
> | 1. Header | The header, plus a status line: exercise and stage |
> | 2. Sale conditions | Key facts (MOP and subsidy recovery, with walk minutes and exit) |
> | 3. Flat types and prices | "Sizes and prices" inside each flat type's block |
> | 4. Resale prices nearby | "Resale prices nearby" inside each flat type's block |
> | 5. Walk to the MRT | Minutes and exit in the key facts; the rest in "Walk to the MRT" |
> | 6. Application rates | "Application rates" inside each flat type's block |
> | 7. Policy reference | Out of the panel: "Income ceilings and grants for this exercise" view |
> | 8. Preview panel | Unchanged in content; header and status line restyled |
>
> No item was dropped. The item lists, counts and reconciliation below are still the reference
> for what the panel can show. `docs/panel_layout.md` ("Outcome") describes the new order.

Phase 1 of the panel reorganisation (2026-11-29). It lists every piece of information the
project panel can show, reconciled across three sources:

- `config/panel_facts.csv` (110 rows; the wording source),
- the panel's rendering code (`web/panel.js`; `web/app.js` for the map items the panel drives),
- the generated site data in `web/data/` for every built release (2026-02, 2026-06 and 2026-11,
  all closed), plus the smoke test's dummy preview (`tests/fixtures/web/preview_root`), since no
  built release is in preview.

Blank counts come from the built JSON. Which wording rows actually render was checked by
opening every panel of every release in headless Chrome and recording each `wording.json` entry
the panel code looked up (scratch script, not part of the site).

Totals in the real data: 20 launched or closed projects, 81 flat-type rows, 62 resale-level
rows (one per project and flat type), 59 HDB comparables rows, 109 rate pools (13 in Feb, 16 in
Jun, 80 in Nov: four dates of 20) and 280 rate rows (34, 42, 204).

## Legend

- **Level.** P = project. F = project × flat type (F-row: one per Annex A supply row, so the two
  2-room Flexi sizes are separate; F-type: one per flat type, so the two sizes share one).
  R = town × flat type × applicant group (HDB's application-rate rows, which can span projects
  and flat types). E = exercise (the same for every project in a release). Pol = policy, looked
  up through the project's classification. V = preview record.
- **States.** pre = preview, lau = launched, clo = closed.
- **Default.** shown = visible without a tap; tap = behind a tap; map = drawn on the map, not
  in the panel.
- **Blank display** "Not published" means the shared `not_published` wording in muted italics.

## 1. Header

| # | What it is | panel_facts row → data field | Level | States, label | Variants | Blank in real data → display | Default |
|---|---|---|---|---|---|---|---|
| H1 | Project name, as the panel's title | `project_name` → `projects.project_name` | P | lau, clo | — | 0/20 | shown |
| H2 | Classification, as a coloured dot plus the word | `classification` → `projects.classification` | P | lau, clo | Standard 9, Plus 7, Prime 4 | 0/20 | shown |
| H3 | Town, beside the classification | `town` → `projects.town` | P | lau, clo | — | 0/20 | shown |

## 2. Sale conditions

| # | What it is | panel_facts row → data field | Level | States, label | Variants | Blank → display | Default |
|---|---|---|---|---|---|---|---|
| S1 | Classification again, as a row | `classification` | P | lau, clo | as H2 | 0/20 | shown |
| S2 | Minimum occupation period ("5-year MOP") | `mop` → `classification_rules.mop_years` | Pol (via classification and the release's policy mapping) | lau, clo | 5 or 10 years | 0/20; code would show "Not published" | shown |
| S3 | Subsidy recovery ("11% subsidy recovery" / "No subsidy recovery") | `subsidy_recovery` → `projects.subsidy_recovery_status`, `subsidy_recovery_pct` | P | lau, clo | `none` 9 (Standard); `per_project` 11 (Plus 6–9%, Prime 10–14%) | 0/20 | shown |
| S4 | What MOP means | `mop_definition` (ui_text) | — | lau, clo | — | — | shown |
| S5 | What subsidy recovery means | `subsidy_recovery_definition` (ui_text) | — | lau, clo | — | — | shown |

## 3. Flat types and prices (one card per Annex A row)

| # | What it is | panel_facts row → data field | Level | States, label | Variants | Blank → display | Default |
|---|---|---|---|---|---|---|---|
| F1 | Card title: flat type, printed variant, floor area ("4-room (with balcony, 93 sqm)") | `flat_type` → `flat_type`, `flat_variant`; `floor_area` | F-row | lau, clo | variant printed 1/81 (Toa Payoh Hillside "with balcony"); 2-room Flexi told apart by area (all 18 projects with 2-room Flexi have two sizes) | variant blank 80/81 → omitted | shown |
| F2 | Indicative price range, excluding grants | `price_range` → `price_min`, `price_max` | F-row | lau, clo | — | 0/81 → "Not published" | shown |
| F3 | Floor area (repeats F1) | `floor_area` → `floor_area_sqm` | F-row | lau, clo | verbatim, e.g. "38 - 40" | 0/81 | shown |
| F4 | Internal floor area | `internal_floor_area` → `internal_floor_area_sqm` | F-row | lau, clo | — | 0/81 | shown |
| F5 | Number of flats | `units` → `units` | F-row | lau, clo | — | 0/81 | shown |
| F6 | Estimated waiting time | `est_wait` → `est_wait_months` | F-row | lau, clo | verbatim: "45", "49/54", "39 / 41" | 0/81 | shown |
| F7 | Lease, only when not 99 years | `lease` → `lease_years` | F-row | lau, clo | CCA 40-year: 1/81 | — | shown |
| F8 | White flat option with HDB's price reduction | `white_option` → `white_option`, `white_price_reduction_sgd` | F-row | lau, clo | 3/81 (Plantation Dew 3-, 4-, 5-room) | reduction blank with option on → label alone (never occurs) | shown |
| F9 | Price note under the cards | `price_note` (ui_text) | — | lau, clo | — | — | shown |

## 4. Resale prices nearby (one card per flat type)

| # | What it is | panel_facts row → data field | Level | States, label | Variants | Blank → display | Default |
|---|---|---|---|---|---|---|---|
| R1 | HDB's printed nearby resale range | `hdb_comparables` → `resale_price_min`, `resale_price_max` | F-type | lau, clo | 48/62 flat types | — | shown |
| R2 | Its basis ("Printed by HDB in its launch annex: resale flats nearby, 93 sqm, about 91 years of lease left") | `hdb_comparables_basis` → `resale_floor_area_sqm`, `comparable_remaining_lease_years` | F-type | lau, clo | area printed as a range for some ("37 sqm - 47 sqm") | — | shown |
| R3 | HDB printed "-" for this type | `hdb_comparables_none` → `no_comparables` | F-type | lau, clo | 11/62 (all 2-room Flexi except Ang Mo Kio 3-room) | its own sentence, muted italics | shown |
| R4 | No HDB comparables row at all | (none: `not_published`) | F-type | lau, clo | 3/62: 3Gen at Plantation Dew and Sembawang Brook, CCA at Toa Payoh Hillside | "Not published" | shown |
| R5 | HDB's note (the # footnote), once per project, under all the cards | `hdb_comparables_note` → `comparable_lease_note` | P (printed per row, deduplicated) | lau, clo | 215–275 characters | — | shown |
| R6 | "Calculated here from HDB resale prices on data.gov.sg" | `resale_basis` (ui_text) | — | lau, clo | — | — | shown |
| R7 | Tier label: lease left, town, 12-month window | `resale_tier_label` → `tier`, `resale_town`, `window_start`, `window_end` | F-type | lau, clo | 85+: 44/62; 75+: 0/62 (never occurs) | — | shown |
| R8 | Typical resale price (median, rounded to $1,000) | `resale_median` → `median` | F-type | lau, clo | tiers 85+/75+ only | — | shown |
| R9 | Middle half of prices, with the small bar (one scale per panel) | `resale_middle_half` → `q1`, `q3` | F-type | lau, clo | as R8 | — | shown |
| R10 | Number of sales | `resale_n` → `n` | F-type | lau, clo | as R8 | — | shown |
| R11 | Full range of prices | `resale_range` → `min`, `max`; `resale_range_show` / `_hide` | F-type | lau, clo | as R8 | — | **tap** |
| R12 | Full-range note ("A few unusual sales can stretch the full range.") | `resale_range_note` | F-type | lau, clo | as R8 | — | **tap** |
| R13 | Rounding note | `resale_rounded` | — | lau, clo | shown when any 85+/75+ level | — | shown |
| R14 | "Too few recent sales of comparable flats in {town} for a typical price." | `resale_too_few` → `tier`, `resale_town` | F-type | lau, clo | reference 6/62, none 11/62 | — | shown |
| R15 | Comparable sales with 75+ years left (count and range) | `resale_comparable_sales` → `comparable_k`, `comparable_min`, `comparable_max` | F-type | lau, clo | many: 6 rows; one: 1 row; zero: 10 rows (adds nothing) | **the "one" case never renders** (gap G1) | shown |
| R16 | All-ages sales for reference | `resale_reference` → `ref_n`, `ref_median`, `ref_median_lease_years` | F-type | lau, clo | tier reference only: 6/62 | — | shown |
| R17 | Resale note ("All 2-room resale flats, not only Flexi") | `resale_note` → `note` | F-type | lau, clo | 18/62 | omitted when blank | shown |
| R18 | Reason no level is shown | `resale_blank_reason` → `blank_reason` | F-type | lau, clo | CCA 1/62 renders; Plantation Dew's 5 tier-none rows carry one that never renders (gap G2) | its sentence, muted italics | shown |

## 5. Walk to the MRT

| # | What it is | panel_facts row → data field | Level | States, label | Variants | Blank → display | Default |
|---|---|---|---|---|---|---|---|
| W1 | Shortest walk, minutes | `walk_mrt_minutes` → `walk_minutes` | P | lau, clo | 1–32 min | 0/20 → "Not published" | shown |
| W2 | Walking distance | `walk_mrt_metres` → `walk_metres` | P | lau, clo | 76–2,564 m | 0/20 | shown |
| W3 | MRT exit reached | `walk_mrt_exit` → `station_name`, `exit_code` | P | lau, clo | — | 0/20 | shown |
| W4 | Walk measured from | `walk_mrt_start` → `start_point_basis` | P | lau, clo | centroid 20/20; inside point 0/20 | 0/20 | shown |
| W5 | Walking speed note (80 m a minute, LTA) | `walk_speed` | — | lau, clo | — | — | shown |
| W6 | Map key: route, straight-line part, exit | `walk_key_route`, `walk_key_gap`, `walk_key_exit` | — | lau, clo | — | — | shown |
| W7 | Flagged walk (start gap over 100 m) | none | P | — | 1 (Chencharu Acres, 190 m, signed off) | **not in the site data; nothing on the page shows it** | — |
| M1 | Site outline, route (solid and dashed), exit and its label, other exits | `site_outline`, `walk_route`, `mrt_exits` | P | lau, clo | — | — | map |
| M2 | Walk label on the route ("About 2 min walk · 174 m") | `walk_map_label` | P | lau, clo | — | — | map |

## 6. Application rates

| # | What it is | panel_facts row → data field | Level | States, label | Variants | Blank → display | Default |
|---|---|---|---|---|---|---|---|
| A1 | Provisional or Final badge, once, beside the as-at date | `rates_provisional_label` / `rates_final_label` → `final` | R (read from the project's first pool) | lau: Provisional; clo: Final | **closed November shows "Provisional"** (gap G3) | — | shown |
| A2 | Applications as at (every date, comma-separated) | `application_rate_as_at` → `as_at` | R | lau, clo | Feb, Jun: one date; Nov: four (5, 7, 9, 11 Nov) | — | shown |
| A3 | Card title: HDB's section, plus its printed flat type ("3-Room and Bigger BTO Flats · 4-Room") | `application_rate_section` → `section`, `flat_type_printed` | R | lau, clo | 2-Room Flexi / 3-Room and Bigger / CCA | — | shown |
| A4 | Projects HDB counts together in the row | `application_rate_pool` → `rate_pools.project_ids` | R | lau, clo | 17 of 109 pools | omitted when one project | shown |
| A5 | Flat types HDB counts together ("5-Room/ 3Gen") | `application_rate_types_pooled` → `flat_types` | R | lau, clo | 5 of 109 pools | omitted when one type | shown |
| A6 | Flats in this application category | `application_rate_units` → `units` | R | lau, clo | — | 0 blank → "Not published" | shown |
| A7 | Applications received (all applicant groups) | `application_rate_applicants` → `applicants` | R | lau, clo | — | 0 blank | shown |
| A8 | Rate per applicant group, with its column headings | `application_rate`, `application_rate_group_heading` → `applicant_group`, `rate` | R | lau, clo | 4 groups (2-room Flexi), 2 (3-room and bigger) | 0 blank | shown |
| A9 | Row with no applicant group (CCA) | `application_rate_no_group` | R | lau, clo | Nov CCA: 4 rows | — | shown |
| A10 | Rates not published (release logged as unpublished) | `rates_unpublished` → `releases.rates_status` | E | clo | 0 releases | — | shown |
| A11 | No pool for the project | `not_published` | R | lau, clo | 0/20 | "Not published" | shown |
| A12 | HDB's definition of the rate, verbatim | `application_rate_definition` | — | lau, clo | — | — | shown |

## 7. Policy reference (inside the project panel, collapsed)

| # | What it is | panel_facts row → data field | Level | States, label | Variants | Blank → display | Default |
|---|---|---|---|---|---|---|---|
| E1 | Heading and "For reference only..." note | `section_policy`, `policy_reference_note` | E | lau, clo | — | — | heading shown, body **tap** |
| E2 | Income-ceiling table: heading, families note, category, ceiling | `income_ceiling`, `income_ceiling_household`, `income_ceiling_category`, `income_ceiling_amount` → `reference.income_ceilings` | E | lau, clo | 6 rows (Feb, Jun), 7 rows (Nov) | 0 blank | tap |
| E3 | In force from / start date not stated | `policy_effective_from`, `policy_effective_unknown` → `policy_registry.effective_from` | E | lau, clo | ceilings: dated in Nov, not stated in Feb and Jun; grants: not stated in all three | "Start date not stated in the HDB sources we captured." | tap |
| E4 | Source links with capture dates | `policy_source` → `source_url`, `retrieved_at` | E | lau, clo | 1–2 links | — | tap |
| E5 | Transition note | `policy_exception` → `policy_mapping.exception_note` | E | lau, clo | Nov ceilings only (about 700 characters) | omitted | tap |
| E6 | Grant tables (EHG, EHG (Singles)): caption, income basis, band, amount | `grant_tiers`, `grant_scheme_heading`, `grant_income_basis`, `grant_band`, `grant_amount` | E | lau, clo | 16 bands each, 32 rows | 0 blank | tap |

## 8. Preview panel

| # | What it is | panel_facts row → data field | Level | States, label | Variants | Blank → display | Default |
|---|---|---|---|---|---|---|---|
| V1 | Title: project name, or the town when the preview names none | `preview_project_name` / `preview_town` | V | pre | — | no real preview | shown |
| V2 | Preliminary badge and "Details may change at launch." | `preliminary_label` | V | pre, labelled Preliminary | — | — | shown |
| V3 | Section heading | `section_preview` | — | pre | — | — | shown |
| V4 | Project (repeats V1) | `preview_project_name` → `project_name` | V | pre | — | "Not published" (dummy B) | shown |
| V5 | Town | `preview_town` → `town` | V | pre | — | — | shown |
| V6 | Flat types | `preview_flat_types` → `flat_types` | V | pre | — | — | shown |
| V7 | Approximate number of flats, verbatim | `preview_approx_units` → `approx_units` | V | pre | — | — | shown |
| V8 | Approximate location | `preview_location_note` → `approx_location_note` | V | pre | — | "Not published" (dummy B) | shown |
| V9 | Not on the map yet | `preview_not_on_map` | V | pre | — | — | shown |

## Counts

68 items in the panel (excluding M1–M2 on the map and W7, which has no data).

| Level | Items | preview | launched | closed |
|---|---|---|---|---|
| Project (P) | 10: H1–H3, S1, S3, W1–W4, R5 | 0 | 10 | 10 |
| Policy via classification (Pol) | 1: S2 | 0 | 1 | 1 |
| Project × flat type, per Annex A row (F-row) | 8: F1–F8 | 0 | 8 | 8 |
| Project × flat type, per flat type (F-type) | 15: R1–R4, R7–R12, R14–R18 | 0 | 15 | 15 |
| Town × flat type × applicant group (R) | 10: A1–A9, A11 | 0 | 10 | 10 |
| Exercise (E) | 7: A10, E1–E6 | 0 | 6 (A10 is closed only) | 7 |
| Preview (V) | 8: V1, V2, V4–V9 | 8 | 0 | 0 |
| Wording only, no data | 9: S4, S5, F9, R6, R13, W5, W6, A12, V3 | 1 | 8 | 8 |
| **Total** | **68** | **9** | **58** | **59** |

Visible by default: 60. Behind a tap: 8 (R11 and R12 behind "Show full range"; E1's note and
E2–E6 inside the collapsed policy section, whose heading is shown). Labels by state:
Preliminary (V2 only), Provisional or Final (A1 only, once per panel), as-at date (A2 only).
No other item carries a state label or a date.

## Reconciliation

### Renders, but its wording isn't in panel_facts.csv

1. **"sqm"** after every floor area (F1, F3, F4): typed in `panel.js` (`sqm`, `flatName`).
2. **"to"** between the two months of the resale window (R7): typed in `panel.js`
   (`${monthName(...)} to ${monthName(...)}`).
3. **"and"** joining pooled project names and pooled flat types (A4, A5): typed in `panel.js`.
4. **": "** after "Applications as at" (A2) and "HDB's note" (R5), and **" · "** between
   classification and town (H2) and in rate card titles (A3): punctuation typed in the JS.
5. **The classification colour dot** (H2): a colour, always beside the classification word.
6. **The close button's "×"** glyph: typed in `index.html` (its accessible name is wording).
7. **Policy source link text** (E4): the URL's host name, derived in the JS.
8. **Number formats**: "$", thousands separators, " – " in ranges, one decimal place for rates,
   "%-d %b %Y" dates. Formats, not wording, but they are display decisions made in the JS.

### In panel_facts.csv, but never renders in the panel

- **Rendered elsewhere, not in the panel:** `site_point`, `site_outline`, `walk_route`,
  `walk_map_label`, `mrt_exits` (map); `planning_areas`, `page_*`, `hosting_privacy`,
  `dataset_credit`, `exercise_toggle`, `flat_filter*`, `project_list_heading`,
  `legend_classification`, `reset_view`, `tiles_*`, `site_link_eligibility`, `load_error`
  (page chrome); `close_panel` (accessible name only).
- **Labels whose values render but whose label never does:** `project_name` ("Project"),
  `town` ("Town"), `flat_type` ("Flat type"), `hdb_comparables_basis`'s label, `resale_note`'s
  label, `resale_blank_reason`'s label, `application_rate_section`'s label.
- **Never reached by the real data:** `rates_unpublished` (no release unpublished);
  `walk_mrt_start` value `osm_outline_inside_point_v3` (every point is a centroid); tier 75+
  (no flat type fell to 75+); `white_option` with no reduction; the `one` value of
  `resale_comparable_sales` (it occurs, but the code misses it: gap G1).
- **`walk_mrt_start` field `start_point`**: shipped, never shown (only the basis is).

### In the site data, but never shown

- `classification_rules.policy_id` and `reference.*.policy_id`: deliberately hidden (user,
  block 6: the month suffix reads as a date).
- `grant_tiers.band_seq`: ordering only.
- `releases.label` and `launch_date`: shown in the exercise toggle, never in the panel, so a
  panel doesn't say which exercise it belongs to.
- `resale_levels.blank_reason` on tier-none rows (gap G2).
- `application_rates.final` beyond the first pool (gap G3).

### Gaps found (pre-existing, not layout)

- **G1. The "one comparable sale" sentence never shows.** `comparable_k` is a string in the
  JSON (`"1"`), and `panel.js` tests `k === 1`. `k >= 2` works by coercion, so only the single
  case is lost: Toa Payoh Hillside's 2-room Flexi should read "1 flat with 75+ years of lease
  left sold, for $450,000." and doesn't. A displayed fact silently dropped.
- **G2. Plantation Dew's no-resale reason doesn't show.** Its five tier-none rows carry
  "No resale flats in Tengah in the resale dataset: no flats there have been resold yet", but
  tier none renders only "Too few recent sales of comparable flats in Tengah for a typical
  price.", which is less precise (there are no sales at all).
- **G3. Closed November is labelled Provisional, with four dates and four copies of every
  table.** `rate_pools` keeps every `as_at` (5, 7, 9 and 11 Nov; schema.md: "Different `as_at`
  dates are all kept"), `ratesHtml` draws every pool, and takes the badge from the first
  (5 Nov, provisional). Each November panel shows 8–16 rate cards with no date on any card,
  under "Provisional · Applications as at: 5 Nov 2026, 7 Nov 2026, 9 Nov 2026, 11 Nov 2026".
  The final figures are the last four cards, unlabelled.
- **G4. Flagged walks aren't in the site data.** The REVIEW flag (start gap over 100 m) lives
  in the run report and check map only; there is nothing for the panel to show.
