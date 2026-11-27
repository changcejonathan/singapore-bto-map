# Slot survey (block 2, 2026-11-06)

Where each slot in `config/slots.yaml` appears in the saved snapshots for 2026-02, 2026-06
and 2026-11, plus the policy pages and datasets. The survey was read-only: scripts lived in the
scratchpad and nothing in `data/` was written. Page numbers are PDF page indexes
(1-based, as pdfplumber counts them), not printed page numbers. "PR" means press release.

Files surveyed (latest snapshot per name):

| Release | Press release | Annex A | Annex B | Rate page |
|---|---|---|---|---|
| 2026-02 | `press_release_2026-11-06T0218.html` | `annex_a_2026-11-06T0212.pdf` (6 pp) | `annex_b_2026-11-06T0218.pdf` (4 pp) | `rates_2026-11-06T0218.html` |
| 2026-06 | `press_release.html` | `annex_a.pdf` (7 pp) | `annex_b.pdf` (4 pp) | `rates_2026-11-06T0151.html` |
| 2026-11 | `press_release_2026-11-06T0211.html` | `annex_a_2026-11-06T0211.pdf` (7 pp) | `annex_b_2026-11-06T0211.pdf` (3 pp) | `rates_2026-11-06T0212.html` |

Every press release keeps its article body (with tables) in the `__NEXT_DATA__` JSON. Each has
exactly one body string containing `<table`, as the PoC found for June.

---

## 1. `project_roster`

**Where:** PR Table 1, all three releases.

| | 2026-02 | 2026-06 | 2026-11 |
|---|---|---|---|
| Title | Table 1: Classification of BTO Projects on Offer in February 2026 BTO Exercise | ...in June 2026 BTO Exercise | ...in November 2026 BTO Exercise |
| Columns | Classification, Project, Town | same | same |
| Rows | 6 | 7 | 7 |
| Class labels | `Standard Projects`, `Plus Projects`, `Prime Project` | `Standard Projects`, `Plus Projects`, `Prime Projects` | `Standard Projects`, `Plus Projects`, `Prime Project` |

- **Unit counts aren't in Table 1.** The plan says the roster holds "unit count". No release
  prints units per project in the PR. The only per-project unit figures are the Annex A supply
  rows (summed) and the site plan tables. The PR gives the **release total** in para 1 (Feb:
  "4,692 BTO flats" in the lead paragraph, beside 4,320 SBF flats; Jun: "6,952 flats"; Nov:
  "7,964 flats"). The roster therefore stores no unit count. `release_total_units` is a
  separate PR fact, and per-project units are summed from `supply_pricing` (a check, not a
  stored fact).
- **Check, done now:** the Annex A supply units summed per release are Feb 4,692, Jun 6,952
  and Nov 7,964, matching the PR exactly. This settles the plan's "still unverified" 7,964.
- **Footnote markers stick to names.** In Feb, Table 1 prints `Redhill Peaks1`, where 1 is a
  footnote saying the project was split across Oct 2025 (1,021 units) and Feb 2026 (1,052
  units). Trailing footnote digits and `~`, `^^`, `##` must be stripped and logged, never kept
  in the name.
- Class labels vary between singular and plural ("Prime Project" or "Prime Projects"), so the
  signature must accept `(Standard|Plus|Prime) Projects?`.

## 2. `supply_pricing`

**Where:** Annex A p1, **Table A(1)(a): `<Mon YYYY>` BTO Flat Supply and Pricing Details**, in
all three releases. Notes are on p1 to p2.

Column headers (identical text in all three; the line breaks differ):
`Project | Estimated Waiting Time @ (months) | Flat Type | Estimated Floor Area * (sqm) |
Estimated Internal Floor Area ^ (sqm) | No. of Units | Indicative Price Range # (Excluding Grants)`

- **Table geometry differs.** In Feb and Jun, pdfplumber returns 7 columns with a 1-row header.
  In Nov it returns **13 columns** (spacer columns) with a **4-row header**: units sit in
  column 11 and the header words are spread over rows 0 to 3. Extractors must find columns by
  header text, never by index.
- **Section rows:** `Standard Projects`, `Plus Projects`, `Prime Project(s)`, with all other
  cells blank.
- **Project and wait cells** appear only on a project's first row. Later rows are `None` and
  carry the value down, as the PoC does.
- **Name markers:** `~` (floor-finish prices, footnote 5) on Sembawang Portico/Brook (Jun),
  Sembawang Anchor (Nov) and Sembawang Deck, Tampines Bliss and Tampines Nova (Feb). `^^`
  (White flats) is on Plantation Dew (Nov).
- **Wait time** is printed as a whole number except `49/54` (Berlayar Rise, Jun) and
  `39 / 41` (Chencharu Acres, Nov, with spaces). It's stored verbatim as text.
- **Floor areas are not always one integer.** Bayshore Sails (Nov) 2-room Flexi prints
  `38 - 40` (floor) and `36 - 38` (internal) in one row covering 322 units. Floor areas
  therefore have to be stored as text verbatim, or as a min/max pair. **Decided (user,
  2026-11-06):** `floor_area_sqm` holds the printed text, plus `_min`/`_max` integers parsed
  from it (equal for a single number). The same applies to internal floor area.
- **Flat type labels seen:** `2-room Flexi`, `3-room`, `4-room`, `5-room`, `3Gen`,
  `CCA ## (40-yr Lease)` (Nov, Toa Payoh Hillside) and `4-room (with balcony)` (Nov, Toa Payoh
  Hillside). The last two aren't in CLAUDE.md's flat-type list (see the CCA and balcony
  findings below).
- **2-room Flexi** appears as two unlabelled rows per project. A(1)(a) doesn't print Type 1
  or Type 2, so `flat_variant` stays blank (see the lease table below).
- **Price format:** `$142,000 - $184,000` everywhere in A(1)(a).
- **Extra price sets (logged only):** footnote 5 `~` gives prices without floor finishes for
  the `~` projects (Jun p2 (a) and (b); Nov p2 one paragraph for Sembawang Anchor; Feb p2
  (a) to (c)). The Nov footnote 6 `^^` gives White-flat reductions.
- **Lease basis:** footnote 4 `#` says "Unless otherwise stated ... 99-year leases". The Nov
  CCA row is 40-year ("(40-yr Lease)"), so the lease must be stored per row: `lease_years`
  is 99 unless the label states otherwise.

### 2-room Flexi lease table (part of `supply_pricing`, logged only)

| | 2026-02 | 2026-06 | 2026-11 |
|---|---|---|---|
| Table | **A(1)(h)** | A(1)(i) | A(1)(i) |
| Title | Indicative Price Range for 2-Room Flexi Flats | ...for 2-Room Flexi Flats (Excluding Grants) | ...for 2-Room Flexi Flats (Excluding Grants) |
| Pages | p5 to p6 | p5 to p6 | p6 to p7 |
| Type headers | `2R Flexi (Type 1) - 40 sqm*`, `2R Flexi (Type 2) - 48 / 49 sqm*` | `- 38 / 40 sqm*`, `- 48 / 49 sqm*` | `- 38 / 40 sqm`, `- 48 / 49 sqm *` |

- **The table letter isn't stable.** It's the next letter after the per-project comparables,
  so it moves with the project count. The signature uses the title core "Indicative Price
  Range for 2-Room Flexi Flats" only, never "A(1)(i)".
- "(Excluding Grants)" is missing from the Feb title.
- Leases 15, 20, 25, 30, 35, 40, 45 and 99 appear in every block. Blocks run across page breaks
  in all three releases (Feb: Kim Keat Crest p5 to p6; Jun: Woodgrove Acres p5 to p6; Nov:
  Bayshore Oasis p6 to p7). This is the PoC's page-break hazard.
- Projects without 2-room Flexi are absent (Feb Tampines Bliss; Jun Kebun Baru Ridge).
- The 99-year rows equal A(1)(a)'s 2-room Flexi rows for every row checked by eye (e.g. Nov
  Plantation Dew: $131,000 - $166,000 and $158,000 - $207,000). **Decided (user, 2026-11-06):**
  this table is logged only. Type 1 / Type 2 are not assigned by price matching, because
  A(1)(a) doesn't print the type. 2-room Flexi rows keep a blank `flat_variant` and are told
  apart by their printed floor area.

### CCA lease table (part of `supply_pricing`, new in 2026-11)

- Nov Annex A p7: **Table A(1)(j): Indicative Price Range for Community Care Apartments**.
  Columns: `Project | Lease Tenure (Year) | CCA 39 sqm *`. Toa Payoh Hillside has leases 15 to
  45 (15, 20, 25, 30, 35, 40, 45). The 40-year row ($151,000 - $192,000) equals the A(1)(a)
  CCA row. Like the 2-room Flexi short-lease rows, it isn't a separate supply row, so it's
  logged only.
- There's no CCA in Feb or Jun BTO. Feb's PR Table 4 has CCAs in the **SBF** exercise, which is
  out of scope.

## 3. `hdb_resale_comparables`

**Where (primary):** Annex A, one table per project, Tables A(1)(b) onwards, under the heading
"COMPARISON OF NEW FLATS AND RESALE COMPARABLES NEARBY".

| | 2026-02 | 2026-06 | 2026-11 |
|---|---|---|---|
| Title | Table A(1)(x): Prices of `<Project>` and Resale Comparables Nearby | Prices of `<Project>` (Excluding Grants) and Resale Comparables Nearby | same as Jun |
| Tables / pages | (b) to (g), p3 to p4 | (b) to (h), p3 to p5 | (b) to (h), p3 to p5 |

- **Columns:** `Flat Type | <Project> (Estimated Floor Area*) | Transacted Prices of Resale
  Flats#`. Each cell holds a price range with the floor area in brackets on the next line,
  e.g. `$600,000 - $680,000` / `(93 sqm)` or `(113 sqm - 116 sqm)`.
- **`-`** means no comparable transactions. The note under each table states it in words, e.g.
  "There are no comparable 2-room resale flats nearby."
- **The remaining lease of the comparables** appears only in each table's `#` note, e.g. "The
  remaining leases for 3-room and 4-room resale comparables are about 91 years". It's stored
  verbatim as `comparable_lease_note`, and the integer is parsed only where the note gives one.
- The BTO-side column joins 2-room Flexi Types into one range (e.g. `$142,000 - $225,000`,
  `(40 sqm - 48 sqm)`). It duplicates `supply_pricing` and isn't stored.
- The flat type cell `2-room Flexi` is split over two lines in Feb and Nov (`2-room` / `Flexi`).
- Nov Toa Payoh Hillside: the 4-room BTO price carries `^` ("Selling prices are based on units
  without balconies"). The table has **no CCA row** and **no 4-room (with balcony) row**.
- **Where (secondary):** PR Table 3, column "Transacted Prices of Resale Flats Nearby #", one
  row per town × flat type. Projects in the same town are merged into one cell (e.g.
  "Sembawang Portico~ Sembawang Brook~"). It's used only as a cross-check against Annex A.
  Jun prints a stray `;` (`$840,000; - $950,000`, `From $413,000;`), so PR Table 3 is not
  a clean source.

## 4. `subsidy_recovery`

**Where:** PR Table 2, all three releases.

| | 2026-02 | 2026-06 | 2026-11 |
|---|---|---|---|
| Title | Table 2: Subsidy Recovery Percentages for Plus and Prime Projects **on Offer in 2026 Feb** BTO Exercise | ...for Plus and Prime Projects in June 2026 BTO Exercise | ...in November 2026 BTO Exercise |
| Columns | Classification, Project, Subsidy Recovery Percentage | same | same |
| Class cell | `Plus Projects`, `Prime Project` | `Plus`, `Prime` | `Plus`, `Prime` |
| Values | 6%, 6%, 12% | 8%, 8%, 10%, 14% | 8%, 9%, 9%, 11% |

- **MOP sentence:** Feb para 5 and Jun para 5 ("...after meeting the 10-year Minimum Occupation
  Period (MOP), owners of Plus and Prime flats..."). Nov para 6 is **reworded**: "When owners of
  Plus and Prime flats sell their flats after fulfilling the 10-year Minimum Occupation Period
  (MOP)...". The PoC regex (`owners of (\w+) and (\w+) flats` right after "(MOP),") doesn't
  match Nov. Under the settled decision, MOP comes from `classification_rules`, so the PR
  sentence becomes a cross-check only. Its signature is "`(\d+)-year Minimum Occupation Period`
  plus `Plus and Prime`" in the same paragraph.
- Jun has a rowspan quirk (`Kebun Baru Breeze` shares `8%` with Kebun Baru Ridge), which the
  rowspan expansion handles.

## 5. `site_plan` (keyed by hand, fields only)

**Sources:**
- 2026-11: Flat Portal images `site_plan_<project>_2026-11-05.png`, all 7 saved.
- 2026-06: brochure site-plan pages. File and page per project are listed below.
- 2026-02: brochure site-plan pages, fetched from HDB's 26FEBBTO folder (user, 2026-11-07).
  File and page per project are listed below ("February brochure pages").

Seen on the Nov images (Toa Payoh Hillside, Plantation Dew). The block table at the right has
these columns:

`Block Number | No. of Storeys | Rental Flats (1-Room, 2-Room) | Home Ownership Flats (CCA,
2-Room Flexi Type 1, Type 2, 3-Room, 4-Room, 5-Room, 3-Gen) | Total`, plus a Total row.
The columns present vary by project.

- **Rental flats are in the table:** Toa Payoh Hillside 232 (174 1-room + 58 2-room) and
  Plantation Dew 102 (2-room). Home-ownership totals match Annex A once rental is excluded:
  TPH 256 + 156 + 436 + 584 = 1,432 ✓ and Plantation Dew 710 ✓.
- **The site plan doesn't split 4-room with and without balcony** (TPH "4 Room" 584 = Annex A
  428 + 156). The unit check must compare 4-room as one total, as it does for 2-room Flexi.
- **The site plan doesn't show White flats** (Plantation Dew 3-, 4- and 5-room = 84, 168 and
  252, equal to Annex A).
- Plantation Dew's legend gives per-block storey bands for rental and 2-room Flexi Type 2
  ("Rental flats from 2nd to 12th storey / 2 room Flexi (Type 2) from 13th to 15th storey for
  block 140A"). This is free text and isn't keyed.
- **Bounding roads** are printed on the plan (TPH: Toa Payoh Rise, Toa Payoh Link, Lorong 1
  Toa Payoh, Toa Payoh West; Plantation Dew: Plantation Walk, Tengah Garden Avenue,
  Plantation Close, and the PIE beyond a reserve site).
- Fields to key (`site_plan_units.csv`, by release + project_name): `block, storeys,
  flat_type, flat_variant, tenure (home_ownership | rental), units`. `bounding_roads` and the
  image's printed reference code `plan_ref` (e.g. `TP N0 C29`, `TG D1 C7`) are per project
  and go in `site_locations.csv`.

2026-06 brochure site-plan pages: see "June brochure pages" at the end. In the June brochures the table columns are the same shape (Kebun Baru Ridge: Block Number, Number of Storeys, 3-Room, 4-Room, Total).

## 6. `site_location` (computed, confirmed by hand, fields only)

Point (lat/lon, `location_method`), outline (polygon from OSM, `outline_method`, OSM id) and
`confirmed_by`/`confirmed_on`. The PoC's `geocode_sites.py`/`site_polygons.py` are the
reference. There are no raw snapshots, only `data/cache/` responses.

## 7. `income_ceilings`

**Where:** Annex B, all three releases. **They are printed per project**, not per flat type alone.

| | 2026-02 | 2026-06 | 2026-11 |
|---|---|---|---|
| Title | **Table B(1)**: Income Ceilings for Feb 2026 BTO Exercise (p2) | Table B: Income Ceilings for Jun 2026 BTO Exercise (p1) | Table B: Income Ceilings for November 2026 BTO Exercise (p1 to p2) |
| First column | `Project` | `Projects` | `Projects` |
| Flat columns | 2-room Flexi (Short Lease, 99-Year Lease), 3-room, 4-room, 5-room, 3Gen | same | **CCA** + same |
| Values | $14,000 / $7,000 (99-yr 2RF) / 3Gen $21,000 | same | $16,000 / $8,000 / 3Gen $24,000, CCA $16,000 |
| Extended family note | "For an extended family, the income ceiling is $21,000. The income ceiling for each family nucleus cannot exceed $14,000." | same | $24,000 / $16,000 |

- The row label carries the class: `Toa Payoh Hillside (Prime)`. A blank cell means the project
  doesn't offer that flat type. The header spans 3 rows ("2-room Flexi" over "Short Lease" /
  "99-Year Lease").
- In Nov the table **runs onto p2**, with the header repeated and Sembawang Anchor on p2.
- Feb also has **Table B(2): Income Ceilings for Feb 2026 SBF Exercise** (out of scope; the
  signature must not pick it up: "BTO Exercise" in the title).
- Within each release every project shows the same value per column, so the policy table is
  keyed by flat category. A per-release check confirms every project row agrees.
- **No launch document states the transition rule.** The plan says Nov 2026 is a transition
  release (new ceilings apply by HFE application date). Neither Annex B nor the PR for Nov
  says so. The PR lead says only "the first sales exercise since the monthly household income
  ceilings were raised to $16,000 for families and $8,000 for singles".
- **Source captured (2026-11-06):** HDB's announcement "Increase in Income Ceilings and
  Greater Support for Families with Children", published 22 August 2026, saved as
  `income_ceilings_announcement_2026-11-06T0533.html` plus its Annex A and Annex B PDFs.
  - Para 3: "the monthly household income ceiling will be raised from $14,000 to $16,000 for
    eligible families who apply for an HFE letter from 24 August 2026". Para 4 covers singles,
    from $7,000 to $8,000.
  - Para 9: the October exercise moved to November "to give potential flat buyers sufficient
    time to ... apply for an HFE letter under the revised income ceilings".
  - Annex A p1: "Table A1: Income Ceilings for Housing and Mortgage Subsidies – Families"
    (Previous / Revised rows) and Table A2 (singles). Extended families: $24,000, family
    nucleus $16,000.
  - Annex B p1: "Households who apply for an HFE letter on or after 24 August 2026: They will
    be assessed under the revised income ceiling". Households whose HFE applications were
    submitted before 24 August 2026 are assessed under the previous ceiling unless they
    re-apply.
  - The 2026-11 mapping row records Annex B's ceilings with an exception_note citing these.

## 8. `financing_rules`

**Where:** Annex B prose, all three releases. There are no tables.

| Fact | 2026-02 | 2026-06 | 2026-11 |
|---|---|---|---|
| Option fee | para 14 (p3 to p4): $500 CCA or 2-room Flexi; $1,000 3-room; $2,000 4-room, 5-room, 3Gen **or Executive** | para 13 (p3): $500 2-room Flexi; $1,000 3-room; $2,000 4-room, 5-room, 3Gen | para 12 (p3): $500 CCA or 2-room Flexi; $1,000; $2,000 |
| Downpayment | para 15: "10% or 20% of the flat price" (HDB loan / FI loan) | para 14 | para 13 |
| Lower downpayment | fn 4: 2.5% for deferred income assessment | fn 4 | fn 4 |
| LTV | fn 5: 75% HDB (from Oct 2024), 75% FI | fn 5 | fn 5 |

- Paragraph numbers shift between releases, so the signature is the section heading
  ("Flat Booking", "Signing of Agreement for Lease") plus sentence patterns ("An option fee of
  $", "must pay N% or N% of the flat price", "Loan-to-Value (LTV) limit").
- The option-fee category list changes with what's on offer (CCA, Executive), so it's stored
  per category named in the sentence.

## 9. `classification_rules`

**Where:** `data/raw/hdb/policy/hdb_flat_classification_2026-10-29.html` (mynicehome.gov.sg).
Only one snapshot exists, so there's no cross-release comparison.

- Table "Standard, Plus, and Prime Housing Framework" (heading "Differences between Standard,
  Plus, and Prime flats"). Columns: blank, `Standard Flats`, `Plus Flats`, `Prime Flats`. Rows:
  `Location`, `Subsidies`, `Sale Conditions`.
- The Sale Conditions cells run items together in the table cells ("This includes:5-year
  MOPRenting out..."). The same items appear as separate text lines elsewhere: `5-year MOP`,
  `Renting out of whole flat allowed after MOP`, `No subsidy recovery upon resale of flat`,
  `10-year MOP`, `No rental of whole flat`, `Subsidy recovery upon resale of flat (less than
  Prime)`, `Subsidy recovery upon resale of flat`. The PoC's line-match approach holds.
- Applicability: "flats launched from the October 2024 sales exercise onwards will be
  classified". This gives `effective_from` = the Oct 2024 exercise.

## 10. `grant_tiers`

**Where:** `grants_2026-11-06T0212.pdf` (file name `EHG-amount-Couples-and-Families-Aug-2024`).

- p1 "Grant amount for first-timer households": table `Average monthly household income | EHG
  amount`, 16 bands from "Not more than $1,500" ($120,000) to "$8,501 to $9,000" ($5,000).
- p2 "Grant amount for couples comprising a first-timer and second-timer households": `Half of
  the average monthly household income | EHG (Singles) amount`, 16 bands from "Not more than
  $750" ($60,000) to "$4,251 to $4,500" ($2,500). pdfplumber returns this table with blank
  spacer rows (52 rows).
- **No effective date is printed** in the PDF. Aug 2024 comes only from the file name, which
  isn't a source, so `effective_from` stays blank with a note (user, 2026-11-06) until HDB's
  announcement of that change is captured.
  Corroboration: the grants guide (`grants_guide_2026-11-06T0212.html`, "Last updated on 23
  August 2026") gives EHG up to $120,000 / $60,000 and income ceilings of $9,000 / $4,500,
  consistent with the PDF's top bands. Nov PR para 8 ("FT singles with a monthly income of
  $4,500 can receive an EHG of $2,500") matches p2's last band. The bands themselves aren't on
  the guide page.

## 11. `allocation_quotas`

**Where:** `modes_of_sale_2026-11-06T0219.html` (js_page snapshot; "Last updated 22 October
2026"). One snapshot.

- BTO tables: "BTO flat distribution for non-seniors for Standard flats" / "...for Plus
  flats" / "...for Prime flats". Columns: `Flat Type`, then First-timer Families [FPPS, FCS
  (Proximity), Others], Second-timer Families [ASSIST (Standard only), FCS (Proximity),
  Others], First-timer Singles [FCS (Proximity), Others]. Rows: Standard has `2-room Flexi`,
  `3-room`, `4-room and bigger`; Plus and Prime have `2-room Flexi`, `3-room and bigger`.
  Values are `N%` or `NA`.
- The seniors' share is prose above the tables: "Seniors have at least 40% or 100 units,
  whichever is higher, of the public supply of 2-room Flexi flats in each BTO project reserved
  for them".
- SBF tables ("SBF flat distribution...") and the ballot-chance tables are out of scope. The
  signature requires "BTO flat distribution".
- The table headings are text lines before each table, not captions, so the extractor pairs
  each table with the nearest preceding heading.
- The rate pages also print their own quota notes (e.g. Jun: "Second-timer families: Up to 20%
  of 3-Room flats and 10% of 4-Room and bigger flats"). They're a cross-check only.

## 12. `application_rates`

**Where:** rate page HTML, all three releases. Sections are collapsed, but the tables are in
the DOM.

| | 2026-02 | 2026-06 | 2026-11 |
|---|---|---|---|
| "as at" | 11 Feb 2026 (final) | 24 Jun 2026 (final) | **05 Nov 2026 (provisional)** |
| Sections | 2-Room Flexi BTO Flats; 3-Room and Bigger BTO Flats | same | **Community Care Apartments**; 2-Room Flexi...; 3-Room and Bigger... |
| Town cell separator | `Bukit Merah- Redhill Peaks (Prime)` (`- `) | `Bishan▪ Lakeview Cascadia (Prime)` (`▪ `) | `▪ ` |

- **2-Room Flexi table columns:** `Town | Number of Units | Number of Applicants |
  Application Rate` [Seniors, First-Timer Families, First-Timer Singles, Second-Timer
  Families]. One row per town. The cell lists each project with its class.
- **3-Room and Bigger table columns:** `Town | Flat Type | Number of Units | Number of
  Applicants | Application Rate` [First-Timer Families, Second-Timer Families]. One row per
  town × flat type. The project list in the town cell varies by flat type (e.g. Jun Ang Mo Kio
  3-Room lists only Kebun Baru Ridge).
- **CCA table (Nov):** `Town | Number of Units | Number of Applicants | Application Rate`,
  with an **empty second header row** and one rate (seniors). Toa Payoh: 256 units, 209
  applicants, 0.8.
- Each table ends with a `MEDIAN` row (colspan), which is stored separately from town rows.
- Flat type labels: `3-Room`, `4-Room`, `5-Room`, `5-Room/ 3Gen`. 3Gen is pooled with 5-room
  (Annex B para 4). Rate-page 4-Room units at Toa Payoh (584) include the balcony variant.
  Units here are pooled across same-town projects (e.g. Jun Sembawang 3-Room 187 = 100 + 87).
- Notes give the rate formula and the "about 20% of applications are from previous launches"
  caveat. They're stored verbatim as page notes.

## 13. `preview_cards` (keyed by hand, fields only)

No preview snapshot exists for any release (2026-11's `preview` row has no file). Fields per
the plan: `town, project_name (if shown), flat_types, approx_units, approx_location_note,
source_file, captured_on`. They'll be confirmed against the first real capture (Feb 2027).

---

## White flats and CCA: what Annex A shows (2026-11)

**White flats, Plantation Dew.**
- Annex A A(1)(a) has **no White rows**. Plantation Dew has the usual six rows (2× 2-room Flexi,
  3-room 84, 4-room 168, 5-room 252, 3Gen 28). The name carries `^^`, and note 6 (p2) reads:
  "For white flat layout, the flat price will be reduced by $6,000 for 3-room flats, $8,600
  for 4-room flats and $9,000 for 5-room flats."
- PR para 9: "Buyers who do not wish to opt for the White flat layout can choose the default
  layout with internal partition walls." White is a **layout option on the same units**, not
  separate supply. No unit count or price range is printed for White flats anywhere, and the
  site plan shows none.
- A White flat-type row could only be built by subtracting the reduction from the printed range
  (a computed figure, against design rule 1 and the "exactly as HDB prints them" rule). It
  would also double-count units in every unit check.
- Proposed instead: White is an **option attribute** on the base rows (`white_option = yes`,
  `white_price_reduction_sgd = 6000/8600/9000` verbatim from note 6). Resale mapping uses the
  base type, because the row *is* the base type. **Decided (user, 2026-11-06): option on the
  base rows.** This replaces the earlier settled decision "White flats as their own flat-type
  rows".

**Community Care Apartments, Toa Payoh Hillside.**
- Annex A A(1)(a) prints CCA as its own row: `CCA ## (40-yr Lease)`, 39 sqm / 36 sqm, 256
  units, $151,000 - $192,000 (40-year lease, not 99). Table A(1)(j) gives the lease ladder
  15 to 45 years.
- The CCA row isn't in the per-project comparables table, and PR Table 3 shows `-` for CCA
  resale. This is consistent with "no resale mapping": CCAs have no resale market (short lease,
  seniors only). There's also no CCA type in the resale dataset (types are 1 ROOM, 2 ROOM,
  3 ROOM, 4 ROOM, 5 ROOM, EXECUTIVE, MULTI-GENERATION).
- Stored as flat type `Community Care Apartment` (CLAUDE.md's label), with `lease_years = 40`
  from the label and `flat_type_printed` keeping HDB's text.

**Also found: `4-room (with balcony)`, Toa Payoh Hillside.** This is its own A(1)(a) row: 93 /
89 sqm, 156 units, $619,000 - $832,000. PR footnote 1 and the A(1)(h) `^` say the comparables
cover "units without balconies". **Decided (user, 2026-11-06):** flat type `4-room`,
`flat_variant = with balcony` (HDB's words), resale mapping 4 ROOM like any 4-room. This
extends `flat_variant` beyond Type 1 / Type 2.

## Datasets

- `resale_prices_2017_onwards.csv`: `month, town, flat_type, block, street_name, storey_range,
  floor_area_sqm, flat_model, lease_commence_date, remaining_lease, resale_price`. Months run
  2017-01 to 2026-10. `remaining_lease` is like "61 years 04 months".
- **There's no `TENGAH` town in the resale data** (26 towns; Tengah is new, with no flats past
  MOP). Plantation Dew's same-town resale level will be tier `none` under the settled rule,
  while HDB prints nearby comparables for it ($322,500 to $858,000). This isn't a mapping
  problem to fix by picking a neighbouring town (that would be a new rule). **Decided (user,
  2026-11-06): tier `none`, with the reason logged.**
- `mrt_station_exits.geojson`: 613 Point features. Properties `OBJECTID, STATION_NA,
  EXIT_CODE, INC_CRC, FMEL_UPD_D`.
- `planning_area_boundary_2019_nosea.geojson`: 55 Polygon features. Properties include
  `PLN_AREA_N, REGION_N`.

## June brochure pages

The 2026-06 site plans are keyed from these brochure pages under
`data/raw/hdb/2026-06/launch/brochures/`. Each PDF page is a two-page spread. The site-plan
page carries the plan's "APPLICANTS ARE ENCOURAGED TO VISIT THE PLACE BEFORE BOOKING A FLAT"
line. Kebun Baru Ridge p8 was rendered and checked by eye: SITE PLAN, a block table with
Block Number, Number of Storeys, 3-Room, 4-Room and Total. The plan ref reads as `AMK N1 C44`
at the low resolution viewed; confirm it when keying.

| Project | File | PDF page | Printed pages | Text layer |
|---|---|---|---|---|
| Berlayar Rise | `berlayar_rise.pdf` | p12 | 18 19 | image (1 embedded image) |
| Kebun Baru Breeze | `kebun_baru_breeze.pdf` | p9 | 13 14 | image |
| Kebun Baru Ridge | `kebun_baru_ridge.pdf` | p8 | 11 12 | image (checked by eye) |
| Lakeview Cascadia | `lakeview_cascadia.pdf` | p9 | 14 15 | image |
| Sembawang Brook | `sembawang_brook.pdf` | p9 | 15 16 | vector text ("SITE PLAN", block table extractable but scrambled) |
| Sembawang Portico | `sembawang_portico.pdf` | p9 | 15 16 | image |
| Woodgrove Acres | `woodgrove_acres.pdf` | p9 | 15 16 | image |

Pages were found by text search. Only Kebun Baru Ridge was viewed. The other six should be
confirmed when the site plans are keyed in (block 3). The brochures also have "UNIT
DISTRIBUTION" pages (unit stacks by storey) that the site plan doesn't need.

## February brochure pages

The 2026-02 site plans are keyed from these brochure pages under
`data/raw/hdb/2026-02/launch/` (fetched 2026-11-08 SGT by `fetch 2026-02`, sources rows
`brochure_<project>`; kim_keat_crest's URL confirmed by the user, the others follow the same
folder pattern and all six downloaded). Each PDF page is a two-page spread. The pages were found
by text search for "SITE PLAN" and the plan's "APPLICANTS ARE ENCOURAGED TO VISIT THE PLACE"
line, then all six were viewed. Each shows SITE PLAN, the project's own logo, the plan, a block
table and a plan reference at the bottom right. p4 of every brochure mentions "site plan" in
its text but is a photo page, not the plan.

| Project | File | PDF page | Printed pages | Text layer |
|---|---|---|---|---|
| Sembawang Voyage | `brochure_sembawang_voyage_2026-11-08T0029.pdf` | p9 | 14 15 | text + 238 images ("ENCOURAGED TO VISIT"; no "SITE PLAN" in text) |
| Sembawang Deck | `brochure_sembawang_deck_2026-11-08T0029.pdf` | p9 | 15 16 | image only (found by viewing: the page before UNIT DISTRIBUTION) |
| Tampines Bliss | `brochure_tampines_bliss_2026-11-08T0029.pdf` | p8 | 12 13 | text + 2 images |
| Tampines Nova | `brochure_tampines_nova_2026-11-08T0029.pdf` | p9 | 14 15 | text + 4 images |
| Kim Keat Crest | `brochure_kim_keat_crest_2026-11-08T0029.pdf` | p9 | 14 15 | text + 1 image |
| Redhill Peaks | `brochure_redhill_peaks_2026-11-08T0029.pdf` | p9 | 14 15 | text + 22 images ("ENCOURAGED TO VISIT"; no "SITE PLAN" in text) |

Printed page numbers were read off renders: Sembawang Deck's at 250 dpi, the others at low
resolution. Confirm them when keying.
