# LEARNINGS (production pipeline)

Issues, workarounds and wrong assumptions found while building `pipeline/`. The PoC's
findings stay in `poc_pipeline/LEARNINGS.md`.

**Index** (added in block 7; the entries below are unchanged, in the order written). Search
for the bold entry title.

- *Fetching and sources:* "First real fetches", "Modes of Sale page is built in the browser",
  "Rate page never reaches network idle", "data.gov.sg rate limit", "Stage 5b blocked by two
  outside services", "fetch on closed releases", "Non-HDB sources get their own list".
- *Launch extraction:* "Annex A table letters move", "Nov 2026 supply table parses
  differently", "2026-11 header cells don't sit over their data", "Comparables tables also
  break across pages", the "(block 3, new bug, fixed)" entries, "2026-06 compared with the
  PoC".
- *Policy:* "Policy slots become keyed", "Feb 2026 prints no 3Gen income ceiling",
  "Corroboration standard for keyed policy", "Nov 2026 transition rule not found in sources".
- *Application rates:* "Rate pages changed separator", "How final and provisional pages
  differ", "Rate-page units equal supply exactly", "Final rates: the earliest snapshot is
  cited".
- *Site plans and locations:* "2026-11 site plans don't fit the site_plan schema", "Two
  November bounding roads fail the 50 m check", "Redhill Peaks has two OSM outlines",
  "Third-party site plans rejected", the "signed off" and "re-confirmed" entries.
- *Resale levels:* "No Tengah resale data", "Resale medians against HDB's printed
  comparables", "data.gov.sg revises past months", "June read the newer resale snapshot
  until pinned", "Five resale gaps not yet explained", "Resale medians against HDB's printed
  comparables, 2026-02 and 2026-11".
- *Licences and the OpenStreetMap pivot:* "Third-party terms", "Site point rule v3", "OSM
  walking network", "Walk validation against OneMap", "OneMap removed from the build", "All
  three releases frozen together".
- *Site build and page:* "Eight of 20 OSM site outlines are wound anticlockwise", "The hidden
  OneMap logo was requested on every page load", "No panel wording for the v3 start-point
  basis", "Publishing refuses unapproved wording", "Preview releases can't be built yet", "A
  fresh clone can't build the site".
- *Tooling:* "Backslashes in shell heredocs", "Third-party fixtures out of git", "First lint
  pass", and the Wrong assumptions section.

## Issues

- **2026-06 press release shows two dates (block 1, 2026-11-05).** The saved
  `press_release.html` header reads "Published Date: 16 June 2026", while its
  `publishedDate` field is `2026-06-16T16:00:00Z` (17 June 00:00 SGT) and para 14 says
  applications open "today (17 June 2026) to 24 June 2026". `status.csv` uses 2026-06-17
  citing para 14; the 16 June header looks like a UTC date rendering.
- **data.gov.sg rate limit (block 1, 2026-11-05).** Without an API key, the public API
  returned HTTP 429 ("try again in 10 seconds") after two calls in quick succession. Fetch
  waits 12 s between data.gov.sg polls and retries 429s with backoff.
- **Rate page never reaches network idle (block 1, 2026-11-05).** `fetch 2026-06` failed
  on `rates`: Playwright's `networkidle` wait timed out after 90 s. Diagnosis (scratchpad,
  nothing saved): the page answers HTTP 200 and fires `load` in 1.6 s, with no waiting
  room, but analytics beacons (analytics.tiktok.com pixel) keep firing after 10 s. The
  two rate tables (104 cells) are already in the DOM while their sections are collapsed,
  so an HTML capture holds the data; a PDF print shows the sections collapsed.
  Decision (user, 2026-11-06): wait for `load`, then up to 15 s for network idle, and
  save anyway with "network idle not reached after 15 s" in the manifest notes. The PDF
  is a visual record only; the block 4 rates extractor checks the tables are present.
  Re-run: `rates_2026-11-06T0151.html` saved, 2 tables, 104 cells, "as at 24 Jun 2026".

- **First real fetches (2026-11-06).** Four rows returned HTTP 404: 2026-02
  `press_release` (`/about-us/news-and-publications/press-releases/...`) and `annex_b`
  (`/-/media/doc/SCEG/20260204---Annex/Annex-B.pdf`), and policy `income_ceilings`
  (`/cs/infoweb/.../flat-and-grant-eligibility`) and `modes_of_sale`
  (`/cs/infoweb/.../modes-of-sale`). The `/cs/infoweb/` paths look like HDB's old site
  structure. URLs left for the user to correct. The February 2026 rate page is still
  online: 2 tables, 87 cells, "as at 11 Feb 2026". Resolved the same day: the user
  supplied new URLs for 2026-02 `press_release` and `annex_b` (both fetched) and
  `modes_of_sale` (fetched); `income_ceilings` was dropped from the policy list on
  purpose (income ceilings come from the administrative annex).
- **HDB has retired its `/cs/infoweb/` paths (2026-11-06).** They now return 404. The
  links printed inside older annexes point to them, and search engines still index the
  old URLs, so neither is a reliable way to find a current HDB page.
- **Modes of Sale page is built in the browser (2026-11-06).** Fetched as `html`,
  `modes_of_sale_2026-11-06T0216.html` was an empty shell: 0 tables, about 1,500
  characters of visible text, no quota wording. Fetched as `js_page`,
  `modes_of_sale_2026-11-06T0219.html` has 8 tables, including "BTO flat distribution for
  non-seniors" for Standard, Plus and Prime flats. The row is now `js_page`. The shell
  snapshot stays in `data/raw/` and the manifest (never deleted); extractors use the
  latest snapshot, which is the js_page one.

- **CLAUDE.md contradicted the plan on MOP (block 2, 2026-11-06).** CLAUDE.md design rule 5
  said "MOP is stored per project, not derived from classification"; the plan and block 2
  prompt say MOP is looked up through classification. Fixed (user, 2026-11-06): that line now
  says MOP is looked up through the project's classification and the release's mapped
  classification version, never stored per project.
- **White flats aren't rows in Annex A (block 2, 2026-11-06).** Plantation Dew (Nov 2026)
  has no White rows, unit counts or price ranges, only note 6 ("reduced by $6,000 / $8,600 /
  $9,000") and PR para 9 (an option on the same units). Separate rows would need computed
  prices and double-count units. Decision (user): an option on the base rows
  (`white_option`, `white_price_reduction_sgd`), replacing the settled "own flat-type rows".
- **New supply-row shapes in Nov 2026 (block 2).** `4-room (with balcony)` at Toa Payoh
  Hillside (own row, 156 units): stored as 4-room with `flat_variant = with balcony` (user).
  Bayshore Sails 2-room Flexi prints floor areas as ranges (`38 - 40`, `36 - 38`): stored as
  text plus min/max (user). CCA row `CCA ## (40-yr Lease)` is priced on a 40-year lease, so
  `lease_years` is stored per row.
- **Annex A table letters move (block 2).** The 2-room Flexi table is A(1)(h) in Feb 2026 and
  A(1)(i) in Jun and Nov; Feb's titles also drop "(Excluding Grants)". Signatures use the
  title core only.
- **Nov 2026 supply table parses differently (block 2).** pdfplumber returns 13 columns and a
  4-row header (Feb and Jun: 7 columns, 1 row). Columns must be found by header text.
- **Nov 2026 MOP sentence reworded (block 2).** "When owners of Plus and Prime flats sell
  their flats after fulfilling the 10-year Minimum Occupation Period (MOP)" no longer matches
  the PoC regex. MOP now comes from classification_rules; the sentence is a cross-check.
- **Rate pages changed separator (block 2).** Town cells read `Bukit Merah- Redhill Peaks
  (Prime)` in Feb 2026 and `Bishan▪ Lakeview Cascadia (Prime)` in Jun and Nov. Nov adds a
  Community Care Apartments table with one rate column and an empty second header row.
- **No Tengah resale data (block 2).** The resale dataset (2017-01 to 2026-10) has 26 towns and
  no TENGAH, so Plantation Dew's same-town level is tier `none`; HDB prints nearby comparables
  for it. Decision (user): tier none, reason logged; no neighbouring-town substitute.
- **Nov 2026 transition rule not found in sources (block 2).** The plan says new income
  ceilings apply by HFE application date for Nov 2026. Neither Annex B nor the press release
  says so (the PR says only "the first sales exercise since the monthly household income
  ceilings were raised"). The policy_mapping exception needs a cited source before it's
  recorded.
  Resolved (user, 2026-11-06): added policy rows `income_ceilings_announcement` (HDB, 22 August
  2026) and its `_annex_a` and `_annex_b` PDFs, then fetched them. URL found by a web search
  for the Annex A folder, with the page path following HDB's news pattern. Para 3 and Annex B
  state the rule: the revised ceiling applies to HFE letter applications on or after 24 August
  2026. The 2026-11 policy_mapping exception_note cites them. Without a captured source the row
  would record Annex B's ceilings with no exception_note.
- **2-room Flexi Type 1/Type 2 by price matching dropped (block 2, user, 2026-11-06).** Annex
  A's supply table doesn't print the type; the PoC inferred it from an exact match with the
  2-room Flexi lease table's 99-year row. That is an inference, not a printed fact.
  `flat_variant` is now filled only where the supply row prints it; 2-room Flexi rows stay
  blank and are keyed by their printed floor area (`floor_area_sqm` joins the key). The
  lease table is logged only. Site-plan checks compare 2-room Flexi as one total. CLAUDE.md's
  data-schema section still describes the PoC's Type N rule (block 6 rewrites it).
- **EHG effective_from left blank (block 2, user, 2026-11-06).** The only date for the EHG
  tiers is "Aug-2024" in the PDF's file name, and a file name isn't a source. effective_from is
  blank with a note until HDB's announcement of that change is captured.
- **EHG table has no printed date (block 2).** The grants PDF's "Aug 2024" is only in its file
  name. The grants guide (last updated 23 Aug 2026) is consistent with its top bands ($9,000 /
  $4,500 ceilings, up to $120,000 / $60,000) but doesn't print the bands.
- **Roster unit counts aren't in the press release (block 2).** Table 1 has no units. The PR
  gives only the release total, which matches the Annex A sum exactly for all three releases
  (Feb 4,692, Jun 6,952, Nov 7,964), so the plan's unverified 7,964 is now confirmed.
- **Income ceilings are printed per project (block 2).** Annex B Table B has one row per project;
  Feb also has a Table B(2) for SBF that the signature must exclude.
- **June brochure site plans are mostly images (block 2).** Only Sembawang Brook's site-plan page
  has a text layer; the others are one embedded image. Pages are listed in the slot survey.
- **Curated files keyed by name, not project_id (block 2, user, 2026-11-06).** Site plans are
  keyed by hand before block 3 assigns project IDs, so `site_plan_units.csv` and
  `site_locations.csv` are keyed by release + project_name. The pipeline resolves project_id
  from the roster (`references` rule) and fails on any unmatched name. `bounding_roads`
  moved from `site_plan_units.csv` (repeated per block row) to `site_locations.csv` (one per
  project), as the plan says, and `plan_ref` (the code printed on each site plan) moved with
  it (user, 2026-11-06). Both files were created header-only. The catalogue check
  rejects a curated file whose header differs from its table in slots.yaml. CLAUDE.md's
  `flat_variant` line was also corrected to the no-price-matching rule.

- **No-comparables is printed per flat type, never as a missing table (block 3, 2026-11-06).**
  Every project in all three releases has its own "Prices of <Project> ... and Resale
  Comparables Nearby" table (Feb 6/6, Jun 7/7, Nov 7/7). Where HDB has no comparables it
  prints `-` in the resale column and the table's `#` note says "There are no comparable
  N-room resale flats nearby." The extractor sets `no_comparables = true` from the `-` and
  fails unless the note names that flat type (and fails if the note names one the table
  lacks). No missing-table rule was needed.
- **Annex A doesn't compare every flat type (block 3, 2026-06).** Sembawang Brook's table has no
  3Gen row, and PR Table 3 prints `-` for Sembawang 3Gen. Nothing is stored for it; the
  cross-check logs "Annex A doesn't list this flat type".
- **PR Table 3 per town (block 3, 2026-06).** Where a town has several projects, Table 3 prints
  one resale range, and it equals each project's Annex A range (Sembawang, Ang Mo Kio). The
  cross-check requires exactly that. Its cells also carry stray characters
  (`$840,000; - $950,000`, `$650,000 -$750,000`, `$740,000 -$771,000`); the cross-check reads
  through them and logs each one. Table 3 is never a stored source.
- **Footnote markers in the press release are `<sup>` links (block 3).** Feb's `Redhill Peaks1` is
  `Redhill Peaks<sup><a href="#FN1">1</a></sup>`. The table parser keeps `<sup>` text out of
  the cell text and records it as the marker, so no trailing digit is ever stripped by guess.
- **The comparables `#` note pattern first matched the column header (block 3, new bug, fixed).**
  `#\s*(.+?making a comparison\.)` started at the `#` of "Transacted Prices of Resale Flats#"
  and swallowed the whole table into `comparable_lease_note`. All checks still passed; it
  was found by reading the processed CSV. The note's `#` always starts a line, so the
  pattern is now anchored there (`^#`, multiline).
- **"(Type 1)" read as note 1 (block 3, new bug, fixed).** Annex A's numbered notes ("5) ~ Prices
  include ...") were split on `N) `, which also matches "2-room Flexi (Type 1) flats". A note
  number is now required to be followed by its marker or a capital letter, and a note ends at
  the next note, table label or upper-case heading, with page numbers dropped.
- **The floor-finish note names 2-room Flexi Types (2026-06).** Note 5 lists prices "for 2-room
  Flexi (Type 1) flats" and "(Type 2)", which the supply rows don't print. The second price set
  is logged verbatim and only its flat-type coverage is checked (2 Flexi entries for 2 Flexi
  rows); no Type is assigned to a supply row from it.
- **Comparables tables also break across pages (2026-06).** Woodgrove Acres' table starts on p3
  and its 4-room and 5-room rows are a headerless table at the top of p4. The extractor reads
  titles, tables and `#` notes in page order and accepts a headerless table only as the first
  thing on its page while the open project's note is still to come.
- **First signature scan is slow (block 3).** The scan reads every latest launch snapshot,
  including the seven June brochures; extracting their text took about 170 s once. Page text
  is now cached by sha256 in `data/cache/text/` (gitignored), and later runs take seconds.
- **2026-06 compared with the PoC (block 3, 2026-11-06).** Every unit count, floor area, price,
  waiting time, project ID, town and classification matches, and all 21 HDB comparables
  rows match the PoC's `resale_vs_hdb.csv`. The only differences are deliberate: 12 2-room
  Flexi rows have a blank `flat_variant` (the PoC's Type by price match was dropped), the 3
  Standard projects have a blank `subsidy_recovery_pct` where the PoC wrote `none` (status
  comes from classification_rules in block 4), and MOP, lat/lon, walk times and resale
  levels are no longer in these tables (blocks 4 and 5).
- **A rule now catches a swallowed note (block 3, user, 2026-11-06).** `plain_text` on
  `comparable_lease_note`: no `$` figure, no table header words (Flat Type, Estimated Floor
  Area, Transacted Prices, Resale Flats#, sqm), at most 400 characters. Rebuilt with the old
  unanchored pattern, the June output fails it on the 15 swallowed notes (564 characters
  each for Sembawang Portico). The other 6 rows pass because they really were correct:
  Woodgrove's and Lakeview's notes sit on the page after their table headers, so the old
  pattern never reached a header there. `tests/unit/test_launch_2026_06.py` keeps this as a
  regression test.
- **2026-06 PoC parity is a permanent test (block 3).** `tests/golden/test_poc_parity.py` fails
  on any drift from the PoC figures other than the listed spec changes (2-room Flexi Type to
  blank, Standard 'none' to blank, fields moved to later blocks). It checks both the
  committed `data/processed/2026-06/` tables and a fresh extraction when `data/raw/` is
  present.
- **Policy slots become keyed (scope change for block 4, user, 2026-11-06).**
  classification_rules, financing_rules, grant_tiers and allocation_quotas are keyed by hand
  into `data/curated/<slot>_entries.csv`, each value with a source_ref and the quoted source
  text, and validated by the existing rules (quote_in_source added for grant_tiers and
  allocation_quotas, which now carry quotes). Their signatures were removed and kept as
  comments in slots.yaml; income_ceilings stays extracted. Recorded in slots.yaml and
  schema.md; the plan's "Policy extractors" wording for block 4 is now out of date.
- **2026-11 header cells don't sit over their data (block 3).** In the 13-column supply table,
  pdfplumber puts "Waiting Time" in cell 2 while the waits are in cell 1, Floor Area in 6
  (data in 5) and Internal Floor Area in 9 (data in 8); Toa Payoh Hillside's comparables
  table does the same with 9 cells a row. Mapping headers to columns by cell index would have
  read blanks or shifted values. Headers are now mapped by position: each header word goes
  to the data column whose x-range holds its centre. The header is also split over 4 rows,
  so the signature check now reads header text down each column before across.
- **A raised '#' broke header word order (block 3, new bug, fixed).** Grouping header words
  into 3-point bands put June's "Price Range #" '#' on its own line ("Indicative # Price
  Range"), and the 'Indicative Price Range' column wasn't found. Words now join a line when
  within 4 points of its first word.
- **2026-11 floor-finish note is one paragraph (block 3).** "Prices at Sembawang Anchor include
  ... The selling prices without these items are $153,000 to $200,000 ..." has no (a)/(b)
  list. Under the logged-only rule it's logged as present, not parsed; the run still checks
  that the '~' projects are the ones the note names.
- **2026-11 lease table continues without its header (block 3).** Bayshore Oasis's block starts
  on p6 (leases 15 to 25) and runs on at the top of p7 with no repeated header; June repeated
  it. Decision (user, 2026-11-06): accept it as a continuation, an exception to the
  downgrade rule, because the table carries the page-break check. It's accepted only if its
  column edges line up with the p6 table's (within 2 pt) and a block is still open; every
  block must still start with its own name at lease 15 and list 15 to 99 exactly, and the
  99-year rows must equal the supply rows. Column edges are read from every row, because
  p6's merged "2-Room Flexi Scheme" header cell hides the edge between the two Type columns.
  The CCA lease table below it on p7 isn't the top table, so it isn't read as more rows.
- **2026-11 comparables (block 3).** Toa Payoh Hillside's table has no CCA and no 4-room (with
  balcony) row, and PR Table 3 prints its CCA row with `-`; that row is skipped in the
  cross-check (CCA isn't a compared flat type). Tengah 3Gen is `-` in Table 3 and absent from
  Plantation Dew's Annex A table, as with Sembawang 3Gen in June. Bayshore Sails and Bayshore
  Oasis share their 4-room comparables.
- **2026-11 visual check (block 3).** Annex A p1 was rendered and all 31 extracted supply rows
  were read against it: waits (including `39 / 41`), both floor-area columns (including
  Bayshore Sails' `38 - 40` and `36 - 38`), units, prices, the CCA row and the balcony row all
  match. This check was done by the model, not by a person.
- **2026-02 '#' note breaks inside its closing words (block 3, new bug, fixed).** Sembawang
  Voyage's note ends "...when making a
comparison." The note pattern needed literal spaces,
  so Voyage's note ran on to Sembawang Deck's closing words and swallowed Deck's title and
  table. The title-before-note ordering check stopped the run before anything was written;
  the pattern now allows any whitespace ("making\s+a\s+comparison").
- **PR Table 3 rows are per project, not per town (block 3, 2026-02).** Feb gives Tampines Bliss
  (Standard) and Tampines Nova (Plus) their own rows with different resale ranges, so the
  June-based "one value per town" cross-check failed. Each Table 3 row is now checked against
  the projects its Project cell names. Kim Keat Crest's 4-room row has an empty Project cell
  (a rowspan that stops one row short); that row is checked against the town's projects
  offering 4-room and the fallback is logged. Feb's "Plus Projects" section row isn't spread
  across every column, so section rows are now recognised by their label.
- **2026-02 is a BTO plus SBF release (block 3).** The press release lead gives "4,692 BTO flats
  offered across six projects" and "4,320 balance flats"; the roster takes the BTO figure,
  which equals the Annex A sum. PR Table 4 ("Starting Flat Prices of Feb 2026 SBF Exercise")
  matches no signature. Annex A has no SBF content. Annex B has both: Table B(1) "Income
  Ceilings for Feb 2026 BTO Exercise" and Table B(2) "... SBF Exercise" on p2, plus SBF
  prose on p1 to p3. Annex B isn't read in block 3; `exclude_title` is now implemented in the
  signature matcher, and only B(1) matches the income-ceiling table.
- **For block 4: Feb's extended-family note is printed twice (block 3).** "For an extended family,
  the income ceiling is $21,000. The income ceiling for each family nucleus cannot exceed
  $14,000" appears under Table B(1) and again under Table B(2), so the income_ceilings
  signature currently fails with "matched more than once". The figures are the same; block 4
  needs to take the note that follows the BTO table.
- **For block 4: rate-page separators (block 3, 2026-02).** Feb's town cells read
  `Bukit Merah - Redhill Peaks (Prime)` after whitespace is collapsed; June and Nov use `▪`.
  slots.yaml `town_separator` already accepts both.
- **Redhill Peaks footnote (block 3, 2026-02).** The `1` is a `<sup>` link in PR Table 1 and is
  stored as `name_markers = 1`; the name is "Redhill Peaks" everywhere, and Annex A prints it
  without a marker.
- **Project count in words (block 3).** The lead paragraph says "7 projects" (Jun) but "seven"
  (Nov) and "six" (Feb); the roster's count check only ran for digits. It now reads number
  words too and is logged as a pass.
- **2026-02 visual check (block 3).** Annex A p1 was rendered and all 22 supply rows were read
  against it; all match. Done by the model, not by a person.

- **Feb 2026 prints no 3Gen income ceiling; Jun 2026 does (block 4a, 2026-11-06).** Feb's Table
  B(1) has a 3Gen column but every cell is blank (no Feb project offers 3Gen). Jun prints 3Gen
  $21,000 (Sembawang Brook), and every other Jun figure equals Feb's. Under the approved rule (a
  version is never changed after it's built), `python -m pipeline policy` stops at Jun and asks
  whether to add 3Gen to the Feb-first version, citing Jun's annex, or to start a new version.
  **Decided (user, 2026-11-06): add it** to `INCOME_CEILINGS_2026-02`. The announcement's Table
  A1 has no 3Gen column (checked: no "3Gen" anywhere in its Annex A, Annex B or body), so the
  row cites Jun's annex (`annex_b.pdf p1 Table B`). Recorded as data in `config/settings.yaml`
  `income_ceiling_additions`, and the build checks that Feb's supply_pricing has no 3Gen flat.
- **Extended-family note picked by position (block 4a).** Feb Annex B p2 prints the note under
  B(1) and again under B(2) (SBF). The note part now has `after_part: ceiling_table`, so it may
  match more than once. The extractor takes the first note after the BTO table ends, and fails
  if a table title comes first. Nov's note is on p2, after the table's continuation.
- **Nov 2026 Table B continues on p2 with its header repeated (block 4a).** Sembawang Anchor is
  the only p2 row. A next-page table counts as a continuation only if its header text is
  identical and nothing but a page number is printed above it. Each page's '$' figures in
  the text must equal the figures in the cells and the records read.
- **Annex letters aren't used (block 4a).** The administrative annex is found by its first-page
  title (slots.yaml `documents: admin_annex`), and the ceiling-table title accepts any letter.
  Feb's title adds "AND SALE OF BALANCE FLATS (SBF) EXERCISES" after "(BTO)", which the
  pattern allows.
- **The announcement's Table A1 is wider than BTO (block 4a).** It prints Previous and Revised for
  CCA, 2-room Flexi (short lease, 99-year), "> 3-room", then resale, HDB loan and EC columns.
  Only the first four are compared; the others are logged. One column's header (the resale
  Plus/Prime flat without a grant) is split across cells by pdfplumber and reads as ''. It
  isn't a BTO column. The Previous row prints CCA $14,000, but the Feb and Jun annexes have no
  CCA column, so that value is logged as not compared. Only the revised extended-family
  figures are printed ($24,000 / $16,000).
- **Admin annexes print only two policy domains (block 4a).** They print income ceilings and
  financing rules, but no MOP, EHG bands or quota shares. The mapping cross-checks for
  classification use the press release's MOP sentence. Those for grants and quotas are done by
  reading the press release's EHG examples and the rate page's quota notes, not by the pipeline.
- **Feb 2026 EHG examples say "about" (block 4a).** "an EHG of about $15,000" and "about $2,500"
  (FT singles). Jun and Nov drop "about".
- **Jun 2026 PR changes a quota (block 4a, for keying).** "From this exercise, the Third Child
  Priority Scheme (TCPS) allocation quota will be increased from up to 5% to up to 10%". If
  TCPS shares are keyed into allocation_quotas, Feb and Jun can't share a version.
- **The Modes of Sale page has no TCPS quota (block 4a, 2026-11-06).** Its three BTO
  distribution tables (Standard, Plus, Prime) have columns FPPS, FCS (Proximity), ASSIST
  (Standard only) and Others; "TCPS" and "Third Child" appear nowhere on
  `modes_of_sale_2026-11-06T0219.html`, nor on any captured rate page. Only the Jun press
  release (para 8, and its summary line) and Jun Annex B p2 (TCPS eligibility, no share)
  mention it. Where the 5%/10% sits within the table isn't stated, so it's not inferred. The
  page states no date for its tables either.
- **No captured source shows the 2026-02 quota table (block 4a).** The Modes of Sale snapshot
  is from 2026-11-06. I first proposed logging Feb's quotas as missing because of the Jun TCPS
  change. **Wrong (user, 2026-11-06):** TCPS isn't in the quota tables, so the change doesn't show
  Feb's table differed, and the rate-page footer applies to Jun as much as Feb. Feb is mapped to
  ALLOCATION_QUOTAS_2026-11 like Jun and Nov.
- **Every administrative annex prints the 90/10 split (block 4a).** Footnote 2, "for 4-room and
  bigger BTO flats, at least 90% of the public flat supply is set aside for first-timer
  families, and up to 10% … for second-timer families", is in Feb `annex_b_2026-11-06T0218.pdf`
  p3, Jun `annex_b.pdf` p3 and Nov `annex_b_2026-11-06T0211.pdf` p2. It's the one quota figure
  contemporaneous with launch, and it's cited in all three allocation_quotas mapping rows.
- **Corroboration standard for keyed policy (user, 2026-11-06).** A keyed version is mapped to
  a release when the release's own documents corroborate it, even partly; `checked_against`
  records the extent (which figures, where, and what isn't covered). So far: grant_tiers 5 of
  32 bands from the press releases; allocation_quotas group totals from the rate pages plus the
  annex 90/10 footnote, not the split by scheme; financing_rules every figure from the annexes;
  classification_rules Plus/Prime MOP from the press releases, not Standard.
- **The seniors' SPS / FCS (Proximity) sub-split isn't keyed (block 4a).** Modes of Sale says
  that within the seniors' quota "half in Standard and Plus projects, and a quarter in Prime
  projects, are set aside" for SPS or FCS (Proximity). allocation_quotas holds only the
  seniors' 40% or 100 units.
- **Allocation-quota quotes can't pin a cell (block 4a, 2026-11-06).** A quote such as
  `… | 10% | 5% | 5% | …` passes `quote_in_source` because the pieces occur in order, but
  short pieces like "5%" occur all over the page. So the 52 keyed table rows were also
  compared, one off, with the cells of the page's three BTO tables (by row label and header
  columns): all equal, and every distribution cell is keyed. A cell-level check isn't part of
  the pipeline.
- **Rate pages print quota group totals, not the split by scheme (block 4a).** Feb, Jun and Nov
  rate pages print the same notes (FT families ≥20% / FT singles ≤65% / ST families ≤15% of
  non-senior 2-room Flexi; Standard 3-room 80/20, 4-room and bigger 90/10; Plus/Prime 90/10;
  seniors 40% or 100 units). They equal the sums of ALLOCATION_QUOTAS_2026-11's columns. Every
  rate page's footer says "Last updated 5 November 2026", so the notes may be current text, not
  as at launch.
- **Seniors' scheme "All" isn't printed (block 4a).** The seniors' rows use scheme `All`, which
  the page doesn't print (the seniors' sentence names no scheme). Kept (user, 2026-11-06) and
  documented in schema.md as the one non-verbatim scheme value.
- **EHG corroboration covers 5 of 32 bands (block 4a).** Each release's press release gives
  five income examples (families $4,000/$7,000/$9,000, singles $3,500/$4,500); all five equal
  the keyed GRANT_TIERS_2026-11 bands (EHG 6, 12, 16; EHG (Singles) 12, 16). No release
  document prints the other 27 bands. The "assumed EHG amounts" lines for starting prices are
  not income-linked and weren't used.
- **Keyed quote order is checked, not position (block 4a).** Plus and Prime share their first
  Sale Conditions items ("10-year MOP", "No rental of whole flat"), so a Prime quote of only
  those items would also match Plus's cell. Starting each quote with its column's own heading
  ("Standard", "Tighter", "Tightest") pins it to the right cell.
- **HtmlDocument can't read the Modes of Sale page (block 4a).** Its `__NEXT_DATA__` holds two
  bodies with tables, so `HtmlDocument.body` raises. Quote checks read the whole page's
  visible text (`documents.page_text`), never the article body.
- **Rate pages: the section name isn't in the table (block 4b, 2026-11-06).** Each section's
  heading ("2-Room Flexi BTO Flats") and its "Number of Applications Received as at <date>"
  line are text lines before the table, so `HtmlDocument.lines` now gives the page's lines with
  a marker per table, and `html_lines` parts match single lines.
- **Rate pages: 'Application Rate' spans one column too many (block 4b).** On every page the
  header's colspan is one wider than the rates the data rows hold (5 vs 4 groups, 3 vs 2, 2 vs
  1 in the CCA table). Columns are read from the sub-header and the data-row width, and the
  mismatch is logged per table.
- **The CCA rate table has no applicant group and no MEDIAN row (block 4b).** 2026-11 table 1
  has an empty sub-header and one rate (Toa Payoh Hillside, 0.8). Its applicant_group is
  blank (D3); only that section may do this.
- **2026-02's two rate snapshots are identical (block 4b).** `rates_2026-11-06T0212.html` and
  `T0218.html` are both final, as at 11 Feb 2026, with the same figures; T0218 is used and
  T0212 logged (D4).
- **How final and provisional pages differ (block 4b).** Final pages (2026-02, 2026-06) print
  "The Number of Applications Received is as at 11:59pm on <date>." Provisional 2026-11 prints
  instead "the application numbers are updated at 8am, 12pm and 5pm daily ... the next and final
  update ... will be on 12 November 2026 at 2pm". Both are signature parts; exactly one must
  match.
- **Rate-page units equal supply exactly (block 4b).** In all three releases every town row's
  Number of Units equals supply_pricing's units for the projects it names, pooled as HDB
  pools (5-Room/ 3Gen together; 2-room Flexi across variants and leases; Feb's Sembawang 3-Room
  row names only Sembawang Deck, which matches its supply). This is now the
  `units_match_supply` rule, which replaced the planned `sum_equals` by town (it couldn't pool
  flat types).
- **2026-11 site plans don't fit the site_plan schema in two places (2026-11-06).** The user's
  keyed rows were imported unchanged into `data/curated/site_plan_units.csv`. (1) `storeys`:
  plans print compound heights such as `26/30` and `7/30` (Bayshore Oasis 908A, 910A), but the
  schema says int with `positive_int`; 27 rows. (2) Chencharu Acres' five rental rows have a
  blank `flat_type` because the plan prints none, but `flat_type` is required. Nothing was
  filled or changed. **Decided (user, 2026-11-06):** `storeys` is text as printed, checked by
  `^\d+(/\d+)?$`; `flat_type` is required only for home_ownership rows (rule `required_if`),
  blank allowed for rental. `flat_type` is the normalised vocabulary for every row (plan "4
  Room" → `4-room`, rental "2 Room" → `2-room`, Bayshore Sails' "2-Room Flexi (Rental)" →
  `2-room Flexi` with tenure rental); `flat_variant` stays as printed.
- **The site_plan `sum_equals` rule checks the wrong thing (2026-11-06).** `sum_equals`
  expects every row of a group to state the same total (as rate rows do) and compares that
  to the target's sum; site_plan rows are parts to be summed. Checked directly instead: plan
  home-ownership units equal Annex A for all 23 project × flat type groups, both ways, and
  total 7,964 (the press release total). **Fixed (user decision, 2026-11-06):** the rule is now
  `sums_match`, which sums both sides per project × flat type and requires equality both ways,
  scoped to projects with plan rows. `run` now validates the release's site_plan rows by every
  site_plan rule (`keyed_checks`), so the required-slot check's "filled" means valid; 2026-11
  passes all 14 site_plan checks.
- **Draft bounding_roads use '|' without spaces (2026-11-06).** schema.md describes
  `site_locations.bounding_roads` as ' | '-separated; the imported 2026-11 values are
  `Bayshore Drive|Bayshore Walk`. **Decided (user, 2026-11-06):** '|' with no spaces is the
  format; schema.md and slots.yaml now say so, and `pipeline/sites.py` `bounding_roads()`
  splits on '|' and trims each name (an empty name fails). Block 5 is its first caller.
- **The PoC's OSM cache was gone (block 5, 2026-11-06).** `data/cache/osm/` was empty; only
  `poc_pipeline/site_polygons.geojson` kept the June outlines. Outlines are now raw snapshots
  (`data/raw/osm/<release>/`, manifest rows), since OSM can drop a construction outline once a
  site is built. The June query on 2026-11-06 returned the same seven ways as the PoC, with
  identical geometry.
- **2026-06 site locations equal the PoC (block 5a, 2026-11-06).** All seven points are the
  PoC's to 0.0 m, by the same rule (five block means, two single name points), and every
  OneMap block point lies inside its outline. June has no bounding_roads keyed yet (no site
  plan keyed), so its road check reports "not run (none keyed)" (user, 2026-11-06).
- **The walk start point changes some walks a lot (block 5a, 2026-11-06).** From the site point
  the June walks (then OneMap routes) equal the PoC's exactly. From the outline edge nearest
  each exit, all 7 walks are shorter: by 1 to 3 minutes for most sites, by 9 minutes for one.
  Two sites change exit. Per-project OneMap figures are not kept here (OneMap's terms; see
  "Third-party terms"); the comparison file, `walk_compare.csv`, was removed in osm-walks
  step 5.

  **Decided (user, 2026-11-06): the site point, as in the PoC.** The panel says the walk is
  measured from the middle of the development; config/panel_facts.csv `walk_mrt_start` records
  how. A walk whose start gap exceeds 100 m (settings.yaml `walk_to_mrt.flag_start_gap_m`) is
  flagged on the check map and in the run report for review; the figure is never changed
  automatically. In June that was 2 of 7 walks.
- **2026-06 derived tables equal the PoC (block 5a, 2026-11-06).** `python -m pipeline
  compare-poc` (data/interim/2026-06/poc_comparison.csv): 14 point coordinates, 7 outlines (id
  and geometry), 28 walk fields and 145 resale fields are the same. The 3 deliberate
  differences: tier `none` rows leave `n` blank where the PoC wrote 0 (Sembawang Brook 3Gen,
  Kebun Baru Breeze 2-room Flexi, Lakeview Cascadia 2-room Flexi). Tier `reference` keeps only
  ref_n, ref_median and ref_median_lease_years, which equal the PoC's n, median and
  median_lease_ceil. Resale window 2025-06 to 2026-05; the last month has 2,126 sales, 104% of
  the 11-month median (minimum 80%).
- **Resale medians against HDB's printed comparables, 2026-06 (block 5a; gaps explained).** 13
  of the 17 pairs with both figures are inside HDB's range, and 4 are below it:
  - *Woodgrove Acres 3-, 4- and 5-room* (85+ medians $508,944, $640,000, $759,000 against HDB
    from $510,000, $650,000, $777,000). HDB's comparables are flats nearby with about 92 years
    of lease left (the table's # note). The 85+ tier is town-wide and includes flats with 85 to
    92 years left, which the PoC's lease-band analysis found 6 to 11% cheaper per sqm than 90+
    in Woodlands (poc_pipeline/LEARNINGS.md, tier simulation, "Unexpected").
  - *Lakeview Cascadia 4-room* (tier `reference`: ref_median $791,444 over 180 Bishan sales of
    all ages, median remaining lease 63 years, against HDB $840,000 to $950,000 at about 71
    years). There were only 9 sales with 75+ years left, so the all-ages reference mixes in
    much older flats. The panel shows it as "for reference", never as the typical price
    (Step 3).
  - No comparison where HDB prints `-` (4 pairs) or prints no row (Sembawang Brook 3Gen).
- **Stage 5b blocked by two outside services (2026-11-06).** (1) `fetch datasets --refetch
  resale_prices` failed twice with "data.gov.sg download not ready after 5 polls": the
  initiate-download call succeeded, but the file wasn't ready within acquire.py's 5 polls x
  12 s. Nothing was saved, and the 2026-10-27 snapshot is still the newest. November's resale
  levels aren't computed from it, though its window would pass the 80% check (2026-10: 2,001
  sales, 94% of the 11-month median), because the user asked for the refetch first. (2)
  `locate 2026-11`: Overpass (overpass-api.de) returned HTTP 502 twice; its /api/status
  returned nothing and a one-node test query returned 504, so the server was down, not the
  query. Nothing was saved. The 7 November OneMap searches are cached.
  **Fixed (user, 2026-11-06):** settings.yaml `datagovsg_polling` (resale_prices 30 polls x
  12 s; 12 s is the floor) and `overpass_endpoints` (overpass-api.de, then
  overpass.kumi.systems; the host that answered goes into the manifest row). The retry on
  2026-11-07 downloaded `resale_prices_2026-11-07T0307.csv`, and overpass-api.de answered the
  November outline query on its first try.
- **data.gov.sg revises past months (block 5b, 2026-11-07).** In the refetched resale
  snapshot, 2026-10 grew from 2,001 to 2,174 sales (late registrations), and 2026-09 went from
  2,240 to 2,239: a past month lost a row. So a release's resale level can change between
  snapshots even for complete months. Frozen releases are protected by their pinned
  inputs.csv. The new snapshot also starts 2026-11 (443 sales), outside every current window.
- **2026-11 resale levels (block 5b).** Window 2025-11 to 2026-10, from the 2026-11-07
  snapshot; completeness 2,174 sales, 102% of the 11-month median. 13 pairs are 85+, 2
  reference (Geylang and Toa Payoh 2-room Flexi), 7 none (Plantation Dew's 5 in Tengah, blank
  with the reason, and Bayshore Oasis and Bayshore Sails 2-room Flexi, 2 sales with 75+ years
  each), and 1 blank (CCA). The build warns that 9 of 22 mapped pairs are reference or none
  (above 1/3); 5 of them are Tengah.
- **Plantation Dew has no OneMap result (block 5b, 2026-11-07).** A OneMap search for
  "Plantation Dew" returns 0 results (no blocks, no name point), two days after launch. The
  point rule stops, so `locate 2026-11` wrote nothing, though the other six points were found
  and all seven OSM outlines matched by exact name (snapshot
  `osm_site_outlines_2026-11-06T1909.json`). Decision (user, 2026-11-06): `locate` writes the
  projects that pass and leaves a pointless one blank, and a defined fallback applies (see
  Workarounds, "Outline centroid when OneMap has no result").
- **Two November bounding roads fail the 50 m check (block 5b, 2026-11-06).** With every
  point proposed, `locate 2026-11` stopped on two of the 20 keyed roads, so nothing was written
  (snapshot `osm_bounding_roads_2026-11-06T2129.json`): Chencharu Acres "Yishun Street 82" has
  no OSM highway of that exact name within 300 m of the outline, and Toa Payoh Hillside "Toa
  Payoh Link" is 80.2 m from the outline edge. The other 18 are 3.3 to 16.6 m away. Reviewed
  by the user (2026-11-07): both are genuine plan-versus-OSM differences (Yishun Street 82 is
  marked under construction on the plan; the plan's boundary includes the park along Toa
  Payoh Link, which the OSM construction outline doesn't). D stays 50 m; both are keyed in the
  new road_check_exceptions column and reported as "exception" (see Workarounds).
- **June site plans keyed (block 5a, user 2026-11-07).** The user keyed the seven June site
  plans (89 unit rows; home ownership 6,952, the press-release total) and plan_ref /
  bounding_roads. Every site_plan check passes, including the sums against supply_pricing (22
  groups). Admiralty Lane and Admiralty Walk are marked as future roads on the Sembawang plans.
- **Overpass down again for June's roads (block 5a, 2026-11-07).** `locate 2026-06` needed a
  new snapshot for the keyed June roads; overpass-api.de returned HTTP 502 and
  overpass.kumi.systems refused the connection, so nothing was saved and `run 2026-06` fails
  only "bounding roads snapshot". Not retried in a loop. Retried once on the user's
  instruction (2026-11-07): overpass-api.de answered, snapshot
  `osm_bounding_roads_2026-11-07T1523.json`. All 13 June roads are found and within 50 m (3.3
  to 14.1 m), including Admiralty Lane (13.0 m Sembawang Portico, 10.7 m Sembawang Brook) and
  Admiralty Walk (8.6 m), though the plans mark both as future roads: OSM already maps them.
- **June read the newer resale snapshot until pinned (block 5a, 2026-11-07).** Not being
  frozen, `run 2026-06` took the newest resale_prices (2026-11-07T0307). The user pinned June
  to the 2026-10-27 snapshot the PoC parity test validated: settings.yaml `input_pins`, which
  `inputs.resolve` reads for a release not yet frozen (a frozen release reads its inputs.csv).
  With the pin, `run 2026-06` rebuilds data/processed/ byte for byte as committed, the parity
  test passes (resale same 145, deliberate 3), and derived_inputs.csv, which `freeze` copies
  to inputs.csv, records `resale_prices_2017_onwards.csv`.
- **June can't be frozen yet (block 5a, 2026-11-07).** `freeze` needs `run` to exit 0, and
  `run 2026-06` exits 2 until the seven June site_locations rows are confirmed (confirmed_by /
  confirmed_on are the user's to fill). Every other check passes (198).
- **Site locations signed off (user, 2026-11-07).** The user reviewed both check maps
  (2026-06 and 2026-11) and is satisfied with every project: "This message is my sign-off".
  On the user's instruction, confirmed_by = Jonathan and confirmed_on = 2026-11-07 were set for
  the seven June projects (Berlayar Rise, Kebun Baru Breeze, Kebun Baru Ridge, Lakeview
  Cascadia, Sembawang Brook, Sembawang Portico, Woodgrove Acres) and the seven November ones
  (Bayshore Oasis, Bayshore Sails, Chencharu Acres, Merpati Meadow, Plantation Dew, Sembawang
  Anchor, Toa Payoh Hillside); no other column changed. The sign-off covers the two November
  road exceptions and the four REVIEW walk flags (June: Sembawang Brook 126 m, Berlayar Rise
  165 m; November: Plantation Dew 112 m, Chencharu Acres 190 m), whose figures stay unchanged.
- **June frozen (block 5a, 2026-11-07).** `run 2026-06` exited 0 (198 checks), then
  `freeze 2026-06` wrote data/processed/frozen/2026-06/ (5 tables, 3 derived, inputs.csv
  pinning resale_prices_2017_onwards.csv, mrt_station_exits.geojson and the two June OSM
  snapshots). The rerun against the frozen copy exited 0 (207 checks, all 8 files byte for
  byte equal, every input pinned). PoC parity on the frozen files themselves (a temp root
  built from frozen/2026-06): 0 mismatches (site point 14, outline 7, walk 28, resale 145 same
  plus 3 deliberate).
- **First site build (block 5, 2026-11-07).** `run 2026-11` exited 0 (199 checks).
  `build-site` wrote web/data/2026-06.json, 2026-11.json and releases.json, and left out
  2026-02 (site_plan and site_location missing), so it exits 2 by design. web/data/ is
  gitignored: the JSON is rebuilt, never committed.
- **Third-party site plans rejected; HDB brochures used for 2026-02 (user, 2026-11-07).** Six
  February site-plan JPEGs saved from Stacked Homes were 1536 px web resizes re-encoded by
  gd-jpeg (quality 82), so not HDB's files as published. On the user's instruction they were
  deleted unregistered (no row, no manifest entry). As for 2026-06, the February site plans
  come from HDB's sales brochures: six `brochure_<project>` rows (kind pdf) in
  config/releases/2026-02/sources.csv under the 26FEBBTO_pdf_selection folder (kim_keat_crest's
  URL confirmed by the user; the other five pattern-based). All six downloaded on 2026-11-08
  SGT; site-plan pages in docs/slot_survey.md, "February brochure pages". The same
  `fetch 2026-02` also took a new rates snapshot (the rates row is repeat=yes); it is kept.
- **February site plans keyed (user, 2026-11-07).** 57 unit rows (home ownership 4,692, the
  press-release total) and six site_locations rows (plan_ref, bounding_roads, notes). Every
  site_plan check passes, including the sums against supply_pricing (17 groups).
- **Redhill Peaks has two OSM outlines (block 5c, 2026-11-07).** In
  `osm_site_outlines_2026-11-07T1652.json` two landuse=construction ways are named exactly
  "Redhill Peaks": way/174078894 (2.67 ha, note "Phase 2", old_name "Redhill Gardens") and
  way/1442277287 (2.27 ha, note "Phase 1"). The rule stops on two matches, so `locate 2026-02`
  wrote nothing. The site plan's three blocks (146A, 147A, 148A) and the OneMap mean point
  lie in way/174078894; OneMap's "Redhill Peaks" block points fall in both outlines. Pending
  the user's decision. The other five
  outlines matched by exact name, and their OneMap points are inside them.
- **OneMap block points go beyond the site plan's blocks (block 5c, 2026-11-07).** OneMap
  lists blocks without a letter suffix for some projects that aren't in the site plan's unit
  table, likely car parks or other non-flat blocks. The point rule (mean of every exact-name block point, as in the PoC) includes them.
  Only observed; the rule isn't changed.
- **Site point rule v2 and same-name outlines (user, 2026-11-07).** v2: the mean of only the
  OneMap block points whose block number is in the project's site_plan_units rows; if none
  is, OneMap's single project point. settings.yaml `site_point_rule` (default v2; 2026-06
  stays v1, frozen). The notes say "Point: v2: ..." and start_point_basis carries `_v2`.
  Same-name outlines: the one containing all of OneMap's points for the site plan's blocks,
  if exactly one does; otherwise stop. Redhill Peaks takes way/174078894 (all 3 site-plan
  block points inside; way/1442277287, "Phase 1", holds none). A confirmed row whose values
  match the proposal now gets its point note refreshed (only the note), so November's notes
  carry the v2 wording; its values, walks and checks are unchanged.
- **2026-02 located (block 5c, 2026-11-07).** All six under v2, every point and site-plan
  block point inside its outline; roads snapshot `osm_bounding_roads_2026-11-07T1702.json`, all
  13 roads found within 50 m (0.0 to 24.7 m; Redhill Close crosses the outline, 0.0 m;
  Admiralty Street, a future road on the plans, is mapped). REVIEW walks: 2 of 6 (start gap
  over 100 m). Two projects have no OneMap blocks yet (project point).
- **June under v2, not applied (block 5c, 2026-11-07).** How far each frozen v1 point would
  move: 0 to 26 m (median 9 m) across the 7. Every v2 point stays inside its outline. Decided
  (user, 2026-11-07): 2026-06 stays frozen under site point rule v1, since every move is 26 m
  or less and every point stays inside its outline. Recorded in that freeze's NOTES.md
  (replaced at the osm-walks re-freeze). `freeze` now writes a NOTES.md for each new frozen
  release with the freeze date and its point rule; rebuilds compare only the CSVs.
- **2026-02 site locations signed off (user, 2026-11-07).** The user reviewed the 2026-02
  check map: "This message is my sign-off". On the user's instruction confirmed_by = Jonathan
  and confirmed_on = 2026-11-07 were set for Sembawang Voyage, Sembawang Deck, Tampines Bliss,
  Tampines Nova, Kim Keat Crest and Redhill Peaks; no other column changed. The sign-off covers
  Redhill Peaks' outline choice (way/174078894) and the 2 REVIEW walks, whose figures stay
  unchanged.
- **2026-02 frozen (block 5c, 2026-11-07).** `run 2026-02` exited 0 (190 checks); `freeze
  2026-02` wrote data/processed/frozen/2026-02/ (NOTES.md: point rule v2), pinning
  resale_prices_2026-11-07T0307.csv, mrt_station_exits.geojson and the two February OSM
  snapshots. The rerun against the frozen copy exited 0 (199 checks, all 8 files equal byte for
  byte, every input pinned). `build-site` then built all three releases (2026-02 6 projects,
  2026-06 7, 2026-11 7) and exited 0.
- **Final rates: the earliest snapshot is cited (user, 2026-11-07).** Later final snapshots
  with identical figures are logged as "final snapshot confirms", not cited. 2026-02 now cites
  `rates_2026-11-06T0212` (the earliest of three identical final pages), not `T0218`, which
  the user expected: T0218 was cited before only because the old rule took the latest. June
  and November have one rate snapshot each (frozen June unchanged).
- **application_rates cites the newest rates snapshot (block 5c, 2026-11-07).** `run 2026-02`
  read the rates snapshot `fetch` took this morning (`rates_2026-11-08T0029`). Every rate is
  unchanged; only source_ref moved from `rates_2026-11-06T0218`. The repeat=yes compare didn't
  drop it because the page's HTML bytes differ while the table is the same. February isn't
  frozen, so its run reads the newest snapshot. Superseded the same day by the
  earliest-final-snapshot rule (entry above).
- **fetch on closed releases (user, 2026-11-07).** A closed release (last status.csv row)
  now skips repeat=yes rows, reported "closed, not re-fetched"; `--refetch` still downloads.
  A manual row with nothing saved whose stage the release has passed (states and stages run
  in step: launched has passed preview, closed has passed preview and launch) is reported as
  "info". So a closed release's missing launch-stage manual file is also only information;
  the required-slot check still catches a missing site plan.
- **Plantation Dew's site-point walk detours (block 5b, 2026-11-06).** From the outline
  centroid, OneMap's walk was about twice the straight-line distance, and much longer than
  from the outline edge; its start gap was over the 100 m flag. The figure isn't changed;
  flagged for review. Every other November point is OneMap's single name point (no block
  numbers yet).
- **Frozen walk times depend on the OneMap cache (block 5, user 2026-11-06).** Walking routes
  aren't raw snapshots: they live only in `data/cache/onemap/route_walk/`, which is gitignored.
  A frozen release's walk_to_mrt rebuilds offline from that cache (each row's `source_ref`
  names the cache file). **Back up `data/cache/onemap/` alongside `data/raw/`**; without it a
  frozen walk can't be rebuilt, only read from the frozen CSV. (Superseded by osm-walks: walks
  now rebuild from the pinned OSM snapshots in `data/raw/osm/`.)
- **The local plan had no "Decisions > Front end" (block 6, 2026-11-07).** The block 6 brief
  pointed to it; `.claude/plan.md` listed the front-end items only as open, and the Claude Doc
  wasn't in the artifact list. The user re-saved the plan with the entry. It matches the
  build, except as in the next entry.
- **Rate pages print units and applicants per row, not per applicant group (block 6).** The
  plan's front-end entry says "units and applicants per applicant group". HDB prints one
  Number of Units and one Number of Applicants per town x flat-type row and a rate per group
  (e.g. 2026-06 Sembawang 2-room Flexi: 461 units, 1,307 applicants, four group rates). The
  panel shows them once per row, labelled "Applications received (all applicant groups)".
- **HDB defines the application rate on its rate page (block 6).** The Important Notes say
  "Application rates for each household type (rounded to one decimal place) = Number of
  applications received for that household type / Public flat supply set aside for that
  household type (rounded to whole number)." The panel quotes this. The same notes say
  "To improve the chances of success, applicants can look for … application rates below the
  median"; that sentence isn't shown (no odds wording, no median rows).
- **Eight of 20 OSM site outlines are wound anticlockwise (block 6).** d3-geo drew them as the
  whole globe minus the site, washing the island view in colour (Tampines Bliss, Tampines
  Nova, Redhill Peaks, Woodgrove Acres, Kebun Baru Breeze, Plantation Dew, Bayshore Sails,
  Bayshore Oasis). The PoC's site_detail.json had the same
  risk. The page now reverses any ring whose d3 area exceeds a hemisphere (`forD3` in
  `web/app.js`; the data is unchanged), and the smoke test fails if any outline is drawn wider
  or taller than 60 px on the island view.
- **The hidden OneMap logo was requested on every page load (block 6).** In the PoC the
  attribution snippet sat in a hidden div, and Chrome still fetches a hidden `<img>`, so every
  visitor's IP reached OneMap before any zoom. The snippet is now inserted when the first tile
  loads (user approved, 2026-11-07); the smoke test checks there are no OneMap requests on the
  island view and that the logo is never requested with tiles blocked.
- **Fewer failed tile requests with tiles blocked (block 6).** 23 failed OneMap requests
  before the cap tripped, against 150–190 in the PoC, when the page opens straight on a
  project via its hash. The cap logic is unchanged; it's probably the single zoom from the
  island view, but this wasn't measured further.
- **No eligibility page had been captured (block 6).** Added `eligibility` to
  policy_sources.csv (the URL the user gave) and fetched it as `js_page` on 2026-11-08 (SGT):
  HTTP 200, title "Flat, Grant, and Loan Eligibility". build-site refuses a link without a
  snapshot.
- **2026-11's newest rates snapshot isn't in the site yet (block 6).** `fetch` saved
  `rates_2026-11-08T0123.html` (as at 7 Nov), but `data/processed/2026-11/` is from the last
  `run`, as at 5 Nov. build-site reads processed tables only, so the page shows 5 Nov until
  `run 2026-11` is repeated.
- **The EHG (Singles) table in the grants PDF isn't for singles (block 6 review, user
  2026-11-07).** `grants_2026-11-06T0212.pdf` is HDB's Couples and Families PDF. p1 is headed
  "Grant amount for first-timer households" (EHG); p2 is headed "Grant amount for couples
  comprising a first-timer and second-timer households" and lists EHG (Singles) amounts. The
  page now captions each table with HDB's heading (`grant_scheme_heading`); a scheme without a
  heading there stops the page.
- **The annexes print no household type for income ceilings (block 6 review).** Table B gives
  "monthly household income ceilings for the various flat types", plus a note with the
  extended-family ceiling and the family-nucleus cap. Every version equals a row of Table A1
  ("Income Ceilings for Housing and Mortgage Subsidies – Families") of the 22 August 2026
  announcement, as policy_registry notes record, so the page labels the table "for families"
  with that basis. build-site stops if a version's registry notes don't name Table A1.
- **data.gov.sg's attribution wording (block 6 review).** The Singapore Open Data Licence
  page (data.gov.sg/open-data-licence, read 2026-11-08) requires "a conspicuous notice
  acknowledging the source of the datasets and including a link to the most recent version of
  this Licence", with the example notice "[Contains information from {name of dataset}
  accessed on {date of access of dataset} from {source of data} which is made available under
  the terms of the Singapore Open Data Licence version 1.0 {URL link to licence}]*". Dataset
  names come from data.gov.sg's metadata API (three calls, cached in
  `data/cache/datagovsg/metadata_<id>.json`): "Resale flat prices based on registration date
  from Jan-2017 onwards", "LTA MRT Station Exit (GEOJSON)", "Master Plan 2019 Planning Area
  Boundary (No Sea)". The access date is each snapshot's manifest `retrieved_at`, per release:
  June's resale levels read the 2026-10-27 snapshot, February and November the 2026-11-07 one.
  The cache is gitignored, so it needs backing up with `data/cache/onemap/`.
- **Preview projects have no coordinates (block 6, user 2026-11-07).** The preview table has
  only an approximate-location note, so preview projects are listed and never placed on the
  map. Revisit at the first captured preview: if the Flat Portal preview shows a location map,
  approximate coordinates may be keyed by hand then, marked as approximate.
- **Fixture script named after a block (cleanup, 2026-11-08).** `make_block5_fixtures.py` was
  named for when it was written, not what it makes. Renamed with `git mv` to
  `tests/fixtures/make_site_fixtures.py` (the OSM, OneMap and MRT-exit excerpts for two June
  sites); its usage line and the two test docstrings that cite it were updated.
- **Dead code (cleanup, 2026-11-08).** `pipeline/derived/compare.py:poc_site_compare` was
  never called: `compare-poc` (`poc_report`) superseded it in block 5 and covers the same
  point and outline comparison. Deleted, with the `geo` import only it used. A sweep found no
  other unreferenced functions, no TODOs and no commented-out code in `pipeline/`, `tests/`
  or `web/`.
- **Two CLI commands wired differently (cleanup, 2026-11-08).** `compare-poc` and `smoke` were
  registered as `lambda: __import__(...)` while every other command has a `cmd_*` function in
  `pipeline/cli.py`. They now have `cmd_compare_poc` and `cmd_smoke`, with the same imports,
  calls and exit codes.
- **Ignore rules that misled (cleanup, 2026-11-08).** `poc_pipeline/web/data/` was ignored,
  yet its `projects.json` and `site_detail.json` are tracked and the golden tests read them.
  The rule couldn't simply go: it also hid the PoC's untracked 0.5 MB `planning_areas.json`.
  It is now narrowed to that one file. `!data/manifest.csv` was dropped: no rule ignores
  that file, so the negation did nothing.
- **Check maps in git (cleanup, 2026-11-08).** The three `data/interim/*/check_map.html` files
  (55-65 KB each) are generated review pages that `run` rewrites, so their diffs can't be
  reviewed. Untracked with `git rm --cached` (the local copies stay) and ignored. The other
  interim CSVs stay tracked as provenance.
- **Dev viewer left untracked (cleanup, 2026-11-08).** `dev/preview_map.html`, written during
  block 6 to show every field of `web/data/` on a Leaflet map, was never committed or
  documented. Now committed with `dev/README.md` (what it shows, how to serve it).
- **Environment: jupyterlab out, ruff in (cleanup, 2026-11-08).** No tracked file uses
  jupyterlab, so it left `environment.yml`. `conda env update` without `--prune` doesn't
  uninstall it, so it stays in existing local envs until one is rebuilt or pruned. ruff is
  pinned to 0.17.2 (conda-forge, 22 Oct 2026, the newest over two weeks old) with `ruff.toml`:
  lint only, rules F, E9, W and I, line length 100, `poc_pipeline/` excluded. The conda
  package installs a `ruff` executable, not a Python module, so it runs as `ruff check`, not
  `python -m ruff`.
- **First lint pass (cleanup, 2026-11-08).** `ruff check` found 31 issues, all auto-fixable:
  29 unsorted import blocks, one unused import (`collections.defaultdict` in
  `pipeline/validate/launch_checks.py`) and one f-string with no placeholders
  (`pipeline/extractors/income_ceilings.py`). They were applied with `ruff check --fix`, which
  writes the files itself, so no file text went through the shell (the backslash-corruption
  risk). Checked afterwards: apart from those two lines, every file has the same lines, only
  reordered (multi-line imports now one name per line, blank lines between import groups
  moved); no backslash lines touched, no NUL bytes. The local working copy of
  `tests/golden/test_poc_parity.py` had CRLF line endings, though git stores it as LF
  (`.gitattributes` eol=lf). ruff keeps a file's line endings, and git normalises them on
  add, so the commit carries only the import move.
- **Third-party terms (2026-11-08).** Read for the decision to go public:
  - OneMap: the Terms of Use (https://www.onemap.gov.sg/legal/termsofuse.html, read
    2026-11-08). Clause 3(a) grants a "non-transferable, non-exclusive, royalty-free,
    revocable licence" to access, view, download and use SLA Data, subject to those terms.
    Clause 3(b) bars storing, distributing, publishing or reproducing SLA Data except as 3(a)
    allows. The introduction says API use also falls under a separate Developer Agreement,
    which wasn't retrieved, and the Terms of Use don't mention API responses or derived data
    such as routes. Still unverified: the Developer Agreement, which the plan already lists.
  - HDB: the Terms of Use page (https://www.hdb.gov.sg/terms-of-use) rendered no text to a
    plain fetch, so its copyright clause wasn't read here.
  - HDB, as the user read them (2026-11-09). MyNiceHome's terms
    (https://www.mynicehome.gov.sg/terms-of-use), an HDB site: no part may be reproduced or
    reused for commercial or any other purposes without HDB's prior written permission. HDB's
    terms on OneMap (https://www.onemap.gov.sg/legal/tncHDB_URA.html): users shall not
    reproduce, publish, display or adapt any part of the information and materials without
    HDB's prior written approval. **Position (user, 2026-11-09):** the site shows facts
    extracted from HDB's documents, with attribution; the documents themselves stay out of
    the repository (next entry).
  - OneMap, as the user read it (2026-11-09): clause 3 bars storing or publishing OneMap data
    beyond what clause 3(a) allows, so nothing published may come from OneMap's API.
  - **Decision (user, 2026-11-08), superseded the next day:** publish the OneMap-derived routes
    and points without asking SLA, accepting a small risk, with OSM routes as the fallback.
  - **Decision (user, 2026-11-09): pivot to OpenStreetMap.** Every published site point and
    walking route will come from OSM: the point from the site's OSM outline (rule v3), the
    walks from an OSM walking network snapshotted per release, at a stated walking speed. The
    published routes and outlines will carry ODbL attribution ("© OpenStreetMap
    contributors"). OneMap's live basemap tiles stay, shown with OneMap's logo and attribution
    as now. The OneMap client leaves the build; `data/cache/onemap/` stays local only, read
    for a validation whose results stay out of git. 2026-02 and 2026-06 will be re-frozen
    deliberately.
- **Site point rule v3 (osm-walks step 1, 2026-11-09).** Added, not yet assigned to a release:
  switching any release now would change its walks (still OneMap, from the current points),
  breaking the frozen rebuilds and asking OneMap for new routes. 2026-11 moves to v3 with the
  OSM walks (step 2); 2026-02 and 2026-06 when they are re-frozen (step 6). Under v3 `locate`
  creates no OneMap client. The point is the outline's area-weighted centre, or, where a
  concave outline puts that outside, its pole of inaccessibility (`geo.inside_point`, polylabel,
  `inside_point_tolerance_m: 1`). A site with no OSM outline stops locate, and no point is
  invented (user, 2026-11-09). Same-name outlines, which rule v2 told apart with OneMap's block
  points: an `osm_id` already set in site_locations.csv is kept (the choice made by hand);
  otherwise the one candidate every keyed bounding road comes within 50 m of; otherwise stop.
  The candidates' roads go in their own snapshot, `osm_bounding_roads_candidates`, because
  snapshot names carry the minute only and `osm_bounding_roads` must stay the chosen outlines'
  query. A read-only dry run on all 20 confirmed sites: every v3 point is the outline centre
  and inside it (none needs the inside point), 27 to 106 m from the outline's edge, and 0 to
  32 m from the current point.
- **OSM walking network (osm-walks step 2, 2026-11-09).** `walk_network.py` and the
  `walk-network <release>` command; `settings.yaml walk_to_mrt.router` picks `onemap` or
  `osm_network` by release (default still `onemap`, so no release changed yet). One Overpass
  snapshot per release, `osm_walk_network`, of the ways passing OSMnx 2.1.1's "walk" filter
  (copied into settings.yaml with its source) in each site's outline box padded by 2.5 km:
  2026-02 35 MB / 57,142 ways, 2026-06 25 MB / 39,724 ways, 2026-11 39 MB / 62,514 ways. Per
  site: the largest connected piece of the graph (OSMnx's default), start and exits snapped to
  the nearest edge, one Dijkstra search, straight gaps added back, 80 m a minute. Two guards: the
  route stays 200 m inside the box (as planned), and, added, the walk must be shorter than the
  start's straight distance to the box edge, which is what proves no exit or path outside the
  snapshot could be nearer. Overpass was down for about an hour on 2026-11-09 (overpass-api.de
  502 even for a 200 m query; kumi.systems, private.coffee and mail.ru timing out or 504); the
  fetches were retried 10 minutes apart and succeeded, nothing worked around.
- **Walk validation against OneMap (osm-walks step 3, 2026-11-09).** OSM walks from the old
  OneMap start points of all 20 sites, against the OneMap walks exported before the pivot to the
  gitignored `data/cache/onemap/walk_reference_2026-11-09.csv`. Per-project results are only in
  the gitignored `walk_validation_<release>.csv` and on the check maps; aggregates only here.
  With OSMnx's filter as approved: all 20 route; the whole walk differs by a median of +6.5%
  (median absolute 11.7%, range -54% to +82%); 4 differ by more than 20% (two of them under
  500 m, where a few dozen metres are a large share); 17 of 20 are longer on OSM; 13 pick a
  different exit, 3 of them a different station. The published minutes would change by -3 to +4
  (median +1), partly from 80 m a minute being slower than OneMap's own pace. In 16 of 20
  OneMap routes some vertex lies more than 25 m from any way in the OSM walk graph.
  - **Issue: OSMnx's walk filter drops Singapore's park connectors.** It excludes every
    `highway=cycleway`, even with `foot=designated` (OSMnx's own comment: "some cycleways may
    allow pedestrians, but this filter ignores such cycleways"). Park connectors are mapped
    that way, signalised crossings included: the Tampines Park Connector's crossing of
    Tampines Avenue 2 (way 894142361, `highway=cycleway`, `foot=designated`,
    `crossing=traffic_signals`) is left out, and the walk to one exit beside it detours 10 km.
    Not changed: the filter is the user's call (raised 2026-11-09).
  - **Decision (user, 2026-11-09):** add a second clause for cycleways open to people on foot
    (`foot` yes/designated/permissive, `access` not private), with the reason in settings.yaml.
    New snapshots for all three releases; the old ones stay registered and on disk, and the new
    manifest rows name the snapshot each supersedes and why (the manifest is append-only, so
    the old rows aren't edited). Acceptance criteria fixed before the rerun: median absolute
    whole-walk difference at most 10%; every walk over 20%, or switching station, explained
    from the check map; no walk crossing an expressway or water without a mapped bridge or
    underpass. For the last, a barrier snapshot per release (`osm_walk_barriers`: motorways,
    rivers, canals, drains, streams, water areas) and `walk_barriers.py`.
  - **Rerun with the cycleway clause (2026-11-09), against the criteria.** Median whole-walk
    difference -0.8%, median absolute 2.5% (was 11.7%): **passes**. 3 walks differ by more than
    20% (one is 20 m on a 55 m walk) and 2 switch station; all 4 projects have explanations,
    kept with the per-project detail in the gitignored notes file and on the check maps:
    **passes**. Their causes: a link OSM doesn't map; OneMap probably crossing ground that OSM
    maps only as private service roads and roads under construction; OSM using a park
    connector's unmarked crossings of a new road that OneMap's network lacks; and a very short
    walk. 7 walks pick a different exit (was 13), 7 are longer on OSM (was 17); the
    published minutes would change by -2 to +4, 17 of 20 by at most 1. Crossings: **fails**
    for one 2026-11 site. A stream runs through that site and its nearest path is across it, so
    the walk's straight start leg crosses water with no bridge mapped, from both the old start
    and the rule v3 point. A second 2026-11 site's start leg crosses a drain from the old start
    only; its v3 walk crosses nothing. Every other walk, from the old starts and from the v3
    points, crosses nothing. 2026-11 not switched: the criteria don't all pass (the user's
    condition); raised with the user.
  - **Decision (user, 2026-11-09): start rule, for every site.** The start snaps to the
    nearest path its straight start leg reaches without crossing an expressway or water
    (unless mapped as a bridge or tunnel). Where that skips a nearer path, `start_note` in the
    walk detail says which path and why, and `run` prints it. The crossing check became a
    permanent `run` check for OSM walks (one per walk), over the release's `osm_walk_barriers`
    snapshot, pinned like the walking network. **Chencharu Acres (2026-11)**, the case behind
    the rule: the stream Sungei Chik Abu runs through the site (12 of its 27 OSM vertices lie
    inside the outline), and the nearest path, Yishun Walk, 131 m from the site point, is
    across it with no bridge mapped. Under the rule the start leg goes 190 m to the Khatib
    Bongsu Park Connector on the site's side, and the walk is 775 m (10 min) to Khatib Exit A,
    against 710 m (9 min) to Exit B straight over the stream. Whether a bridge will be built
    across the stream within the site isn't known; nothing is assumed.
  - **Issue: the crossing check had missed long barrier segments (fixed 2026-11-09).** It
    skipped any barrier line with no vertex near the walk, so a long straight segment
    crossing the walk with both ends far off went untested. It now compares bounding boxes.
    Found by a unit test of the start rule. Rerun with the fix: no new crossing.
  - **Rerun under the start rule (2026-11-09).** Median absolute difference 2.5% (unchanged);
    4 walks over 20% (one more: the start rule moved one 2026-11 start leg off the far side of
    a drain, making that walk shorter than OneMap's) and 2 switching station, all explained;
    no walk, from the old starts or the current points, crosses an expressway or water
    without a mapped bridge or underpass. All three criteria pass. 8 walks pick a different
    exit; published minutes would change by -2 to +4, 17 of 20 by at most 1.
- **2026-11 confirmations cleared (2026-11-09).** As approved by the user, `confirmed_by` /
  `confirmed_on` ("Jonathan", 2026-11-07) were cleared on all 7 2026-11 rows of
  `site_locations.csv` before 2026-11 moves to rule v3 and the OSM walks; nothing else in the
  rows changed. `locate` never overwrites a confirmed row, so this lets it write the v3
  points. The user re-confirms the points together with the new walks on the check map; until
  then 2026-11's site_location is "missing" and `run` exits 2.
- **2026-11 switched to rule v3 and the OSM walks (2026-11-09).** settings.yaml defaults are
  now `site_point_rule: v3` and `walk_to_mrt.router: osm_network`; 2026-02 (v2) and 2026-06
  (v1) keep their rules and OneMap until they are re-frozen. `locate 2026-11` wrote the 7 v3
  points from the existing outline and road snapshots (no new query): every point is its
  outline's area-weighted centre (the step 1 dry run put the moves from the old points at 0 to
  32 m across all 20 sites). `run 2026-11` routed all 7 over the walking network. Every walk
  passes the crossing check; one start leg is moved by the start rule (Chencharu Acres,
  above). Against the walks published before: every walk keeps its station, 2 change exit, 3
  differ by more than 20% (all three under 400 m), and the minutes change by -2 to +1.
  Bayshore Oasis's walk relies on two unmarked crossings of
  Bayshore Drive (park connector ways tagged `crossing=unmarked`), marked on the check map for
  the user's review. `build-site` leaves 2026-11 out ("required slots missing:
  site_location") until the user re-confirms.
- **2026-11 re-confirmed (user, 2026-11-09).** The user reviewed the 2026-11 check map (v3
  points, OSM walks), including Bayshore Oasis's two unmarked crossings of Bayshore Drive, and
  accepted them: "This message is my sign-off". So no rule against unmarked crossings of major
  roads was added. On the user's instruction confirmed_by = Jonathan and confirmed_on =
  2026-11-09 were set for all 7 2026-11 projects (Bayshore Oasis, Bayshore Sails, Chencharu
  Acres, Merpati Meadow, Plantation Dew, Sembawang Anchor, Toa Payoh Hillside); no other column
  changed. The sign-off covers Chencharu Acres's moved start leg (190 m start gap, REVIEW flag)
  and the walk figures as routed. 2026-11 is not frozen.
- **2026-11 closed, not frozen (2026-11-13).** Final rates "as at 11:59pm on 11 November 2026"
  (snapshot 2026-11-13T1851); status.csv closed 2026-11-11; `run 2026-11` passed as closed (213
  checks) and `build-site` built it. Freeze timing changed (user, 2026-11-13): all three
  releases are frozen together at osm-walks step 6, after step 5's renames, so none is frozen
  twice.
- **Step 4 wording (user, approved 2026-11-12).** New panel row `walk_speed` ("Walking time at
  80 m a minute, based on LTA's Transport Impact Assessment Guidelines, which treat 400 m as
  about a 5-minute walk."), under the walk facts; `walk_key_route` "Walking route (OpenStreetMap
  paths)"; `walk_route` notes; `page_attribution` credits OSM for site outlines, site points and
  walking routes, with OneMap for the live street map only; the build_site.py credit lines
  likewise. Until step 6 re-routes 2026-02 and 2026-06, their walks are still OneMap's, so this
  wording is wrong for them in between; nothing is published before the merge after step 6.
- **OSM copyright page as a source (user, 2026-11-12).** `osm_copyright` in
  policy_sources.csv and `web.links`; the page turns "© OpenStreetMap contributors" in the
  approved attribution into a link to it (the wording itself unchanged), and the smoke test
  checks the link. Issues on the way:
  - openstreetmap.org answered the fetcher's browser User-Agent with HTTP 429 ("Unknown
    Error", Retry-After 0): it refuses browser-like clients from scripts. One test request with
    the pipeline's own name ("bto_visualiser pipeline", as the Overpass client sends) returned
    the page. `acquire.py` now sends that name to `www.openstreetmap.org` (OWN_NAME_HOSTS); every
    other host keeps the browser User-Agent.
  - The policy source list labels every row's publisher "HDB" and saves to
    data/raw/hdb/policy/. The uncommitted manifest row's publisher was set by hand to
    "OpenStreetMap Foundation", with a note saying so; the file stays where the list puts it.
  - The smoke check first matched every `p.attrib` link (the data.gov.sg credit lines are
    `p.attrib` too); page and check now select `[data-w=page_attribution]`.
- **Step 6 begun before step 5 (2026-11-18).** The plan listed step 5 (remove OneMap) before
  step 6 (re-freeze), but a frozen release rebuilds its walks through the OneMap client, offline
  from the cache: deleting the client first would have broken both frozen rebuilds. So step 6's
  unfreeze and switch come first, then step 5's removal, then (after the user's review) the
  freeze of all three releases.
- **2026-02 and 2026-06 unfrozen (osm-walks step 6, 2026-11-18).** As planned (user,
  2026-11-09), `git rm` of data/processed/frozen/2026-02/ and 2026-06/ (first frozen
  2026-11-07; recoverable from git history), after pinning their inputs.csv snapshots in
  settings.yaml input_pins. Rebuilt unfrozen, still under their old rules and OneMap: every
  table, derived table and the input list equal the removed frozen files byte for byte
  (2026-02: 190 checks, 2026-06: 198). The frozen-rebuild check of the full checks ends here.
- **2026-02 and 2026-06 confirmations cleared (2026-11-18).** As approved (user, 2026-11-12:
  re-confirm their 13 locations), `confirmed_by` / `confirmed_on` ("Jonathan", 2026-11-07) were
  cleared on all 13 rows (2026-02: 6, 2026-06: 7) of `site_locations.csv`; nothing else in the
  rows changed. `locate` then writes their v3 points; until the user re-confirms, both runs exit
  2 ("required slots missing: site_location") and `build-site` leaves both out.
- **2026-02 and 2026-06 switched to rule v3 and the OSM walks (osm-walks step 6, 2026-11-18).**
  settings.yaml has no per-release rule or router left: every release is v3 and osm_network.
  `locate` wrote the 13 v3 points from the existing outline and road snapshots (no new query):
  every point is its outline's area-weighted centre, 0 to 32 m from the old point (two were
  OneMap project points already on the outline centre). `run` walked all 13 over each release's
  existing walking-network snapshot (cycleway clause) and checked them against its barrier
  snapshot: every walk passes the crossing check, and the start rule moved no start. Against the
  removed frozen files, only derived/walk_to_mrt.csv changed; the input list gains the two OSM
  snapshots. 2 walks change station (2026-02 Tampines Bliss, 2026-06 Woodgrove Acres, both
  among the explained switches of the step 3 validation), and 5 are flagged for a start gap over
  100 m. One walk relies on unmarked crossings (2026-02 Kim Keat Crest: two cycleway crossings),
  marked on the check map for the user's review, as Bayshore Oasis's were.
  - Tests: those that test rules v1 / v2 and OneMap walks get the old per-release lines back in
    their copy of settings (`pre_switch_rules` in test_derived_sites.py) until step 5 removes
    them. The PoC parity report (`compare.poc_report`) records a point or walk difference as
    "intended" where the release uses v3 / the OSM router, with the decision cited; outlines and
    resale tiers must still match the PoC exactly. (Superseded the same day by step 5, below.)
- **OneMap removed from the build (osm-walks step 5, 2026-11-18).** As planned (user,
  2026-11-09): pipeline/clients/onemap.py, walk_validate.py and the `walk-compare` and
  `walk-validate` commands deleted; rules v1 / v2, the no_onemap_result fallback and the
  OneMap router removed (settings.yaml keeps `site_point_rule: v3`, which the freeze notes
  record; the per-release router setting is gone); walk_to_mrt.py keeps only the shared exit
  loading; `onemap_route` is now `network_route` (walk_routes, panel_facts, the page);
  geo.decode_polyline (OneMap's route encoding) deleted. The PoC comparison (`compare-poc`) now
  covers outlines and resale tiers only: the PoC's points and walks came from OneMap, so they are
  no longer compared, which supersedes the "intended" marking of the switch above (and keeps
  OneMap-derived values out of the tracked tests). Outlines 7/7 and resale 145 + 3 deliberate
  still match. The check map lost the OneMap block points and the step 3 validation layer; it
  keeps OneMap's live tiles as its basemap, as the page does. Tracked OneMap output removed:
  data/interim/2026-06 and 2026-11 walk_compare.csv (OneMap routes; still in git history, so the
  fresh public repo, not this one, is the clean copy); poc_comparison.csv and the three
  site_location_proposed.csv rewritten without OneMap values. Tests: the v1 / v2 / OneMap tests
  removed with them; locate tests now run under v3, with expected points computed from the
  fixture outlines (no PoC OneMap points left in tests/). make_site_fixtures.py no longer writes
  OneMap fixtures; rerun, it rewrites every tracked excerpt byte for byte. The local untracked
  copy in tests/fixtures/2026-06/onemap/ is left on disk (ignored, unused). Rerunning `locate` and
  `run` for all three releases changed no curated row, processed table or walk.
  - Slip: one test rename (`onemap_route` to `network_route`, two lines) was made with `sed`,
    against the rule to edit code only with the editor tool; the diff was checked and held only
    those two lines.
- **Honest client name for openstreetmap.org approved (user, 2026-11-19),** after the fact.
  Open item for block 7 (user): the OSM copyright page sits under data/raw/hdb/policy/ with a
  hand-set publisher, because the policy source list is HDB's; plan a correct home for non-HDB
  policy sources.
- **2026-02 and 2026-06 re-confirmed (user, sign-off given 2026-11-16).** The user reviewed both
  check maps (v3 points, OSM walks), including Woodgrove Acres' new route (Marsiling Exit C),
  Kim Keat Crest's two unmarked cycleway crossings (accepted), Tampines Bliss's station switch
  (Tampines East) and the flagged start gaps: "This message is my sign-off". On the user's
  instruction confirmed_by = Jonathan and confirmed_on = 2026-11-16 were set for the 13
  projects (2026-02: Sembawang Voyage, Sembawang Deck, Tampines Bliss, Tampines Nova, Kim Keat
  Crest, Redhill Peaks; 2026-06: Berlayar Rise, Kebun Baru Breeze, Kebun Baru Ridge, Lakeview
  Cascadia, Sembawang Brook, Sembawang Portico, Woodgrove Acres); no other column changed.
- **All three releases frozen together (osm-walks step 6, 2026-11-19).** `run` exited 0 for
  2026-02 (190 checks), 2026-06 (198) and 2026-11 (213, closed with final rates), then `freeze`
  wrote data/processed/frozen/<release>/ for each, its inputs.csv pinning the osm_walk_network
  and osm_walk_barriers snapshots. Against the first freezes (2026-11-07) of 2026-02 and
  2026-06, as the plan required, only derived/walk_to_mrt.csv, inputs.csv (the two OSM
  snapshots added) and NOTES.md (rule v3, the walks section) changed; the other 7 files are
  byte-identical (corrected from "8" in block 7: each release has 10 files). 2026-11 is frozen for the first time.
- **Docs after the pivot (osm-walks step 7, 2026-11-19).** docs/schema.md now describes rule v3,
  the OSM walks and their checks, with no OneMap route cache or block points. In this file,
  per-project figures that came from OneMap (walk times and metres, start gaps, block numbers
  and point moves) were replaced by aggregates (counts, ranges, medians) in place; the entries
  are otherwise kept as written. The removed figures stay in git history, so the fresh public
  repo is the clean copy.
- **build-site rejects an OSM walk with no network part (2026-11-09).** After the sign-off,
  `run 2026-11` passed (203 checks) but `build-site` stopped: "2026-11_BEDOK_1: walk route has
  3 points, expected at least 4 (site point, OneMap route of 2+, exit)". Bayshore Sails's start
  and exit snap to the same point on the walking network (network 0 m; walk 76 m = start leg
  57 m + end leg 19 m), so the route is site point, one network point, exit. The check was
  written for OneMap routes, which always have 2+ points; it was never reached for an OSM walk
  because `build-site` left 2026-11 out until it was confirmed, and the stage test doesn't
  build the site. Not worked around; stopped for the user's decision. Fixed as approved by the
  user (2026-11-09): routes of 3+ points are accepted and a one-point network part is written as
  a zero-length line; the stage-level OSM walk test now runs build-site (without the smoke test).
- **No panel wording for the v3 start-point basis (2026-11-09).** With the route fix,
  `build-site` wrote web/data/2026-11.json, but the smoke test stopped: no 2026-11 panel opens.
  The page throws "wording walk_mrt_start has no value osm_outline_centroid_v3": the
  panel_facts `walk_mrt_start` wording maps the v1/v2 bases only, not `osm_outline_centroid_v3`
  or `osm_outline_inside_point_v3`. Neither the build-site coverage check nor the build-site
  tests (no smoke test) look at wording values; only the browser smoke test does. The wording is
  the user's to approve (osm-walks step 4); stopped for it. Resolved 2026-11-09: the user
  approved both rows ahead of step 4, and `build-site` now stops when any value the page looks
  wording up by (`VALUE_WORDING`) has no row, before the smoke test.
- **Third-party fixtures out of git (2026-11-08).** Untracked and ignored: 32 HDB PDF pages,
  9 HDB HTML excerpts (press releases, rate pages, policy pages), the 8 raw OneMap responses
  in `tests/fixtures/2026-06/onemap/`, and `poc_pipeline/resale_blocks.csv` (OneMap
  geocoding of resale addresses, used only by PoC scripts). The data.gov.sg and OSM excerpts
  stay tracked. Tests open these files through `local_fixture()` in `tests/unit/conftest.py`,
  which skips with the file's path and the command that rebuilds it: on a clone without them,
  250 tests pass and 104 skip. `make_fixtures.py` rebuilds the HDB files from `data/raw/`;
  `make_site_fixtures.py` rebuilds the OneMap files from `data/cache/onemap/`. The frozen
  rebuilds and `build-site` read none of these files. Then removed from every commit with
  `git filter-repo`.
- **make_site_fixtures.py had stopped working (2026-11-08).** Its `Recorder` overrode
  `OneMap._get(kind, path, params)`; `_get` gained `refresh` in block 5 (re-asking OneMap for an
  empty search), so the script failed with a TypeError. It now passes `refresh` through.
- **Fixture scripts wrote CRLF on Windows (2026-11-08).** `write_text` without `newline`
  wrote CRLF, and the OneMap cache files hold CRLF. Git had normalised the committed fixtures
  to LF, so a local rebuild didn't reproduce the bytes the tests had run on. Both scripts now
  write LF. A rebuild reproduces all 49 untracked fixtures and the tracked excerpts byte for
  byte.
- **Publishing refuses unapproved wording (user, 2026-11-24).** `build-site --publish` stops
  (exit 1, nothing written) while any panel_facts.csv row is `not approved`; a plain
  `build-site` still builds and keeps the NOTE.
- **Non-HDB sources get their own list (block 7, user 2026-11-24).** Resolves the open item
  above (OSM copyright page under data/raw/hdb/policy/ with a hand-set publisher).
  `config/reference_sources.csv` has the usual columns plus `publisher`; `fetch reference`
  saves each row to `data/raw/reference/<publisher folder>/` (publisher lower-cased, other
  characters as `_`) with that publisher in the manifest. The `osm_copyright` row moved there
  from policy_sources.csv. Its snapshot was copied byte for byte to
  `data/raw/reference/openstreetmap_foundation/` with a new manifest row whose notes start
  "moved from <old path>"; the old file and row stay (raw files are never deleted, the
  manifest is append-only), and `check` no longer counts a row named that way as an orphan of
  its old list. No new fetch. `web.links` may name a row of either list.
- **Preview releases can't be built yet (block 7, 2026-11-24).** Found while writing the
  runbook: `run` refuses a release whose state is `preview` ("run handles launched or
  closed"), and nothing builds the `preview` table; the planned
  `data/curated/preview_entries.csv` (schema.md) doesn't exist. `build-site` and the page
  handle a preview, but only the smoke test's dummy (`tests/fixtures/web/preview_root`) has
  exercised them. The first real preview (February 2027) needs a code task before it can be
  shown. Recorded in the runbook; not built here (out of block 7's scope).
- **A fresh clone can't build the site (block 7, 2026-11-24).** Found while writing the
  README quickstart: `build-site` reads the MRT exits file named in the walks' source_ref and
  the planning areas from `data/raw/datagovsg/`, and dataset names from
  `data/cache/datagovsg/metadata_<id>.json`, all gitignored. No pipeline command writes the
  metadata cache (the three files came from one-off calls in block 6), and a fresh
  `fetch datasets` would save timestamped names, not the pinned paths. So the site builds only
  with the backed-up files. Matters for the public repository step; not changed here.
  **Fixed (user, 2026-11-26; branch fresh-clone-build):** `build-site` now reads its
  data.gov.sg inputs from the tracked `data/processed/site_inputs/` (MRT exits, planning areas
  already reduced, dataset names, and an inputs.csv of the raw sha256s), deriving them again
  when the raw files are present. Dataset names come from a new source kind,
  `datagovsg_metadata`: three rows in dataset_sources.csv, fetched 2026-11-26 (three calls to
  the metadata endpoint used in block 6), each a snapshot with a manifest row. The names equal
  the old cache's. The web/data output is byte-identical, and a copy of exactly the files git
  would hold (no data/raw/, no data/cache/) builds and passes the smoke test. The old
  `data/cache/datagovsg/` is no longer read.
- **Five resale gaps not yet explained (block 7, 2026-11-24).** Computing the write-up's
  figures from the frozen tables: of 42 project x flat-type pairs with an 85+ median and an
  HDB comparables range, 34 are inside it. June's 3 outside (Woodgrove Acres) are explained
  above. February's Tampines Bliss 3- and 4-room and Kim Keat Crest 3-room, and November's
  Sembawang Anchor 4-room, are above HDB's range; November's Bayshore Sails 3-room is below
  it. The plan's validation rule is "gaps explained in writing"; these five aren't yet. Open
  item; nothing changed.
  **Fixed (user, 2026-11-26; branch resale-gaps):** explained in writing in the next entry.
- **Resale medians against HDB's printed comparables, 2026-02 and 2026-11 (branch
  resale-gaps, 2026-11-26; gaps explained).** Each of the five levels was recomputed from its
  pinned resale snapshot with the pipeline's lease parser and tier rule: every n and median
  equals the frozen figure, so no level is wrong. HDB's comparables were compared with the
  sales behind each level by remaining lease, floor area and street, using only the pinned
  snapshots (`python dev/resale_gaps.py`). Street distance is from the site point to the
  street's nearest mapped point in the release's pinned OSM walking network, barriers and
  bounding roads; a long street can pass near the site while its blocks are far away, and
  streets outside the 2.5 km box or mapped under another name are missing (Tampines North
  Drive 1, Tampines Central 7, Tampines Street 86, Canberra View, Canberra Walk, Lorong 1A Toa
  Payoh). Nothing in the data shows which flats HDB used, so a sale at exactly HDB's end price
  is consistent with being a comparable, not proof of it.
  - *Tampines Bliss 3-room (2026-02):* ours $608,000 (85+, 95 sales); HDB $530,000 to
    $580,000 at 67 sqm, about 88 years left. Our 85+ tier is mostly 68 to 69 sqm flats (67 of
    95 sales) with a median of 93 years left. The town's 15 sales matching HDB's printed
    attributes (67 sqm, 86 to 90 years left) have a median of $562,000, inside HDB's range;
    10 of the 15 are inside it, and both of HDB's end prices occur among them ($530,000 and
    $580,000, on Tampines Avenue 8 and Avenue 9). The gap matches the flats with HDB's
    printed attributes, which are a cheaper subset. Flat size, lease and block are tied
    together here (the matching flats sit in a few blocks, on Tampines Avenue 8 and 9, Street
    43 and Central 7), so the data can't say which of them drives the price. Location doesn't
    explain it: only one 85+ sale is on a street within 1 km of the site (Tampines Street 22,
    $520,000).
  - *Tampines Bliss 4-room (2026-02):* ours $770,000 (307 sales); HDB $688,000 to $758,000
    at 92 sqm, about 88 years left. Matching floor area alone (92 sqm) leaves the median at
    $768,000, and matching lease alone gives $793,500. Only the 11 sales matching both (92
    sqm, 86 to 90 years left) have a median inside HDB's range: $738,000, with 9 of the 11
    inside. All 11 are in blocks 868 and 869 on Tampines Avenue 8, and both of HDB's end
    prices occur there ($688,000 and $758,000). The 85+ tier is mostly 93 sqm flats with
    about 94 years left. The gap matches the flats with HDB's printed attributes, which are a
    cheaper subset. Flat size, lease and block are tied together here (the matching flats sit
    in two blocks), so the data can't say which of them drives the price. The data can't
    show whether those blocks are HDB's comparables: Avenue 8's nearest mapped point is about
    2.3 km from the site.
  - *Kim Keat Crest 3-room (2026-02):* ours $801,000 (75 sales); HDB $710,000 to $768,000 at
    68 sqm, about 93 years left. Lease and floor area don't explain this gap: the tier
    already matches HDB's attributes (67 of 75 sales at 68 sqm, median 94 years left).
    Location does. The 12 sales on Toa Payoh East, the street nearest the site (about 150 m),
    have a median of $760,000, and 9 of the 12 are inside HDB's range. Both of HDB's end
    prices occur on that street ($710,000 at block 263, $768,000 at block 262). 45 of the
    tier's 75 sales are in Bidadari (Alkaff Crescent, Bidadari Park Drive, 1.0 to 1.3 km
    away), with medians of $815,000 and $825,000. Bidadari is counted in Toa Payoh town, and
    it pulls the town-wide level above HDB's nearby range.
  - *Sembawang Anchor 4-room (2026-11):* ours $655,000 (230 sales); HDB $588,888 to $635,000
    at 93 sqm, about 93 years left. Lease and floor area mostly match HDB's (183 of 230 sales
    at 93 sqm, median 92 years left), and restricting to both still gives $645,944, above
    HDB's range. Location explains part of it. On the streets nearest the site, 85+ sales are
    cheaper: within 1.5 km there are 53, with a median of $608,000, inside HDB's range, and
    Sembawang Crescent (about 1.1 km) has 20 with a median of $619,344. The tier also
    includes the Canberra estate (Canberra Crescent median $736,000, Canberra View $828,000),
    at 1.6 km or more, or not in the snapshot. The sales closest to the site, on Sembawang
    Drive, have only about 88 years left, so they don't match HDB's attributes. HDB's end
    prices both occur on Canberra Street and Canberra Walk. The data can't pin the gap on one
    cause beyond this.
  - *Bayshore Sails 3-room (2026-11):* ours $628,800 (45 sales); HDB $662,000 to $705,000 at
    62 to 69 sqm, about 82 years left. HDB's comparables are older than our tier allows:
    about 82 years left, and our tier starts at 85. In the 12-month window, Bedok has 4
    three-room sales with 80 to 84 years left at HDB's floor areas. All 4 are at Bedok
    Central, blocks 219 to 221 (about 1.6 km away), with a median of $680,000. Their lowest
    and highest prices are $662,000 and $705,000, exactly HDB's printed range. The rule's
    85-year floor excludes them, so our 85+ tier draws on Bedok North, Chai Chee and Bedok
    Reservoir. Those streets are 1.9 to 3.5 km from the site, and none of the tier's sales is
    within 1.5 km. So the gap follows from the tier rule's lease floor and from where Bedok's
    newer flats are; the rule worked as designed.

  **Decided (user, 2026-11-26): keep the 85+ tier rule; no change and no re-freeze.** The
  85-year floor can exclude HDB's comparables when they are older (Bayshore Sails) and
  include older flats than HDB's when theirs are newer (Woodgrove Acres, 2026-06 entry above).
  The panel shows both figures, each labelled with its basis.
- **Street map made click-to-load (user, 2026-11-26; branch street-map-click).** Until now
  OneMap's tiles loaded as soon as the map was zoomed in past 3x, which selecting any project
  does, so most visits contacted OneMap without the visitor choosing it. On a phone the
  tiles even loaded behind the full-screen panel, where they couldn't be seen. Now a "Show
  street map" button appears once zoomed in past 3x, with the privacy line beside it.
  Nothing contacts OneMap until it is pressed, and the same button then reads "Hide street
  map" and removes the tiles. The choice lasts only while the page is open; nothing is
  stored. The retry cap, the fallback line and the attribution are unchanged; the button is
  hidden once the cap trips. On a phone the button and privacy line first took 218 x 108 px
  of the 358 x 223 px map, so on narrow screens (760 px or less) the privacy line moved below
  the map and only the button stays on it (user, 2026-11-26). New wording rows `tiles_show`
  and `tiles_hide`, and reworded `tiles_privacy` ("Singapore Land Authority" in full) and
  `page_attribution`, were approved by the user ("approved Jonathan 2026-11-25", as given).
  The smoke test checks that no OneMap request is made when zoomed in before the press, and
  that "Hide" stops tile requests.
- **Public repository prepared (user, 2026-11-27; branch public-prep).** The public
  repository is a single-commit `git archive` of `main`; this repository becomes the private
  archive.
  - `poc_pipeline/` is export-ignored. The golden parity tests and `compare-poc` read
    `tests/golden/poc_expected/`, written by `make_poc_expected.py`, which keeps only the
    columns they read. It drops what the PoC got from OneMap: site points, walks, the
    B_500m and B_1000m resale variants (resale blocks placed with OneMap), and the outlines'
    `onemap_points_outside`. `test_poc_expected.py` checks the files equal the maker's
    output wherever the PoC is present.
  - `dev/writeup_numbers.py` skips A17 and A18 where the private history is absent.
  - CI runs the smoke test with `--no-live-tiles`, which blocks OneMap on every page and
    skips the live part.
  - New wording row `hosting_privacy` (GitHub Pages may log visitors' IP addresses),
    approved by the user ("approved Jonathan 2026-11-27").
  - GitHub Pages can't publish from a private repository on a free plan, so the deploy job
    runs only once the repository is public (`if: !github.event.repository.private`); the
    build job, with the tests and smoke test, runs either way.
  - The first CI run passed but warned that checkout@v4, upload-artifact@v4 (inside
    upload-pages-artifact@v3) and setup-micromamba@v2 target Node.js 20, which GitHub has
    deprecated. The workflow now uses checkout@v7, setup-micromamba@v3,
    upload-pages-artifact@v5 and deploy-pages@v5, all on Node 24 with the same inputs
    (user, 2026-11-29).
  - `dev/public_audit.py`'s first run gave 50 hits, all by chance:
    - 28 coordinates: 7-decimal OSM values ending in 0 equal 6-decimal OneMap route points,
      and 4-decimal planning-area pairs.
    - 22 figures: "705" inside "705,000", a project's "82" years of lease, "232" rental
      flats, "at least 4" points against a 4-second OneMap walk.

    The rules were tightened and documented in the script:
    - single values need 8 or more decimals;
    - pairs must be adjacent with 5 or more decimals;
    - a figure must stand alone, and needs the word OneMap under 1,000;
    - one-digit figures are skipped.

    Each hit was checked by hand before its rule changed. A planted control copy (a OneMap
    search point and route point, a OneMap walk figure, a path, an email, fake secrets and
    an extra HTML file) is caught by every check. Limit: a OneMap point rounded to 4
    decimals or fewer isn't detected.
- **The "Show street map" button was easy to miss (user, 2026-11-29).** On the live site the
  user missed the button and read the map as broken: a live probe found no fault (every
  request 200, no CSP or referrer policy from Pages, all paths relative; only the browser's
  own `/favicon.ico` request 404s, outside the subpath). The button was small, outlined and
  appeared only once the zoom passed 3x. On a phone it was never in view: the panel is a
  full-screen sheet over the map, and closing it zoomed back to the island, hiding the button.
  Changes, as the user specified:
  - the button is filled, larger, with a map icon, and shows as soon as a project is
    selected; once pressed it turns outlined;
  - on phones (760 px or less), closing the panel keeps the map zoomed into the project with
    its route and the button in view, scrolled into view; "Whole island" clears the route;
  - `<link rel="icon" href="data:,">` stops the favicon request;
  - a post-deploy CI job (`live-smoke`) runs the smoke test against the deployed URL with
    OneMap blocked, after waiting until the site serves the build (Pages caches for
    max-age=600 s). No new wording.
- **Panel gaps found in the layout inventory (2026-11-29; docs/panel_inventory.md G1–G4).**
  Found while listing what the panel shows; none fixed yet, all raised with the user:
  - G1: `resale_levels.comparable_k` is a string in the site JSON ("1"), and `panel.js` tests
    `k === 1`, so the one-comparable-sale sentence never renders (Toa Payoh Hillside 2-room
    Flexi). `k >= 2` works only by JavaScript's coercion.
  - G2: tier-none rows with a `blank_reason` (Plantation Dew, 5 rows) show "Too few recent
    sales..." and never the stated reason.
  - G3: `rate_pools` keeps every `as_at`, and the panel draws every pool with the badge of the
    first, so closed November shows "Provisional" over four undated copies of each rate table.
  - G4: the walk REVIEW flag (start gap over 100 m) isn't in the site data.

  G1 to G3 fixed on branch `panel-fixes`, one commit each (user, 2026-11-29). No frozen or
  processed file changed: all 30 files in `data/processed/frozen/` are byte-identical after
  the rebuild, and `run` exits 0 for February, June and November.
  - G1 cause: `build_site.value()` converted a value by the display format of the last panel
    fact naming its field, so a field named by a `text` fact stayed a string. Fix: convert by
    the column types slots.yaml declares (`catalogue.column_types`), with a `types:` map added
    for the derived tables' computed figures; a value that isn't a number in an int column
    stops the build; a single-field fact with a numeric format must sit on a numeric column.
    The literal "one format per field" check would have failed on six multi-field facts that
    rightly mix a label with figures (walk_map_label, income_ceilings.category, grant_tiers
    scheme and income bounds), so it holds single-field facts only. web/data change: these
    are now numbers, values unchanged: resale comparable_k, comparable_min, comparable_max,
    ref_n, ref_median, ref_median_lease_years; walk_minutes, walk_metres; HDB comparables'
    comparable_remaining_lease_years; white_price_reduction_sgd (November); grant band_seq.
    Toa Payoh Hillside's 2-room Flexi now shows "1 flat with 75+ years of lease left sold".
  - G2 fix: `panel.js` shows a `blank_reason` alone, in place of "Too few recent sales...".
    `build-site` checks every resale row with a reason has tier none and comparable_k 0, or
    both blank (the CCA row, which has no resale flat type: the check as first worded would
    have failed on it), and no level figure. No web/data change (page only).
  - G3 fix: `build-site` writes only the rates the panel shows: a closed release's final rows,
    a launched release's newest as-at date. It checks one as-at date per release (none allowed
    while launched: rates aren't required then), every row final when closed and none when
    launched; rates logged as unpublished stop the build. `panel.js` shows the one date and
    takes the label from those rows. web/data change: November's application_rates 204 -> 51
    rows and rate_pools 80 -> 20, all as at 11 Nov 2026 and final; February and June
    unchanged (one date each). The smoke test checks every closed panel reads "Final
    Applications as at: <date>" and a dummy launched release (served by route, never in
    web/data) reads "Provisional".
- **Front-end redesign, "Void Deck" (branch redesign-void-deck, 2026-12-03).** Following an
  design critique (made with the Impeccable skill; its files stay local and are git-ignored),
  the page was restyled and the panel restructured. Changes:
  - The panel opens with key facts (walk, MOP, subsidy recovery), then one table of flat
    types (From and To prices, units).
  - Each flat type then gets its own folding block, holding sizes, resale prices nearby and
    its application rate.
  - The policy tables moved to an exercise sheet ("Income ceilings and grants for this
    exercise").
  - The side column gains a List | Table switch: an unranked table of every Annex A row in
    the exercise.
  - New in the panel: Previous and Next buttons; Back and Forward now follow project
    selection (pushState).
  - Flat-type filter: the matching block moves first and is tinted; the others fold.
  - Phones: an open project shows a map strip above its details.
  - Classification colours changed to three equal-weight hues with no red.
  - Barlow fonts are bundled in `web/vendor/fonts/` (SIL OFL), so there is no outside font
    request.
  - 25 new `ui_text` rows in panel_facts.csv are `not approved` until the user approves them,
    so `build-site --publish` refuses until then.
  - Smoke test: resale checks now find `.resale-pair[data-flat]`; new checks cover
    Previous/Next and Back, the exercise sheet, and the exercise table.
  - The `cream-palette` warning from the Impeccable detector stays: the ground is the brief's
    terrazzo grey, chosen deliberately.
  - Flat type first (same day). The user said visitors mostly know their flat type already,
    so the panel follows that type.
    - The prices table at the top and the notes block at the foot were removed.
    - Each flat type's block now holds the type's whole record, in three sections: sizes and
      prices, application rates (with the Final/Provisional line, gloss and HDB's definition),
      and resale prices nearby (with the two-sources caveat, the middle-half gloss and HDB's
      note).
    - Blocks start folded, so together they list the project's flat types. The type chosen in
      the filter opens first.
    - The walk section drops the minutes and exit, which the key facts already show.
    - Wording: `rate_type_heading` was replaced by `block_flats` ("Sizes and prices").
    - The smoke test expects one identical rates line per flat type that a rate pool covers.
- **What the larger floor area includes; balcony rows unclear (2026-12-03).** Annex A's supply
  table heads the larger figure "Estimated Floor Area*". Its footnote is identical in February,
  June and November 2026: "* Refers to the estimated area of the whole apartment, comprising
  the internal floor area and the air-conditioner ledge."
  - The floor plans in June's Annex A agree ("APPROX FLOOR AREA ... Inclusive of Internal Floor
    Area of ... sqm and Air-Con Ledge"). So `size_heading` reads "{area} sqm including air-con
    ledge (internal {internal} sqm)".
  - The footnote doesn't mention balconies. The one balcony row so far is 2026-11 Toa Payoh
    Hillside, "4-room (with balcony)", 93 / 89 sqm.
  - November's Annex A has no floor plans, and no saved document shows one for that project.
    Its only balcony mention is "^Selling prices are based on units without balconies." on
    the comparables table.
  - So balcony rows use their own row, `size_heading_balcony`, approved as "{area} sqm
    (internal {internal} sqm)", and their block summary is unlabelled. Nothing is inferred
    about whether the 93 sqm counts the balcony.
  - The user chose not to save a brochure for this. **To do at each new exercise:** if a
    saved document (for example a Flat Portal save) shows a with-balcony floor plan with an
    "Inclusive of ..." line, flag it to the user so they can revisit this wording.

## Workarounds

- **data.gov.sg files need two API calls (block 1, 2026-11-05).** The dataset URLs in the
  PoC's `sources.csv` are catalogue search pages, not files; the PoC files were saved by
  hand. `kind=datagovsg` keeps the catalogue URL, reads the `d_...` id from `resultId=`,
  calls `api-open.data.gov.sg/v1/public/api/datasets/<id>/initiate-download`, then
  `poll-download`, which returns a short-lived signed S3 URL in `data.url` (the table
  dataset also returns `status: DOWNLOAD_SUCCESS`; the GeoJSON ones don't). Both calls
  answer HTTP 201 on success. The file extension comes from the signed URL's path
  (`.csv` for resale prices, `.geojson` for MRT exits and planning areas). Checked live
  on 2026-11-05 with metadata calls only; no file was downloaded.

- **Re-fetching a repeat=no row (2026-11-06).** fetch skips a repeat=no row once it has
  any snapshot, even a bad one, and raw files are never deleted. To re-fetch
  `modes_of_sale` after switching it to `js_page`, its row was set to `repeat=yes` for
  one `fetch policy` run, then set back to `no`. Replaced the same day by
  `fetch <target> --refetch <name> [--reason "..."]`, which downloads one row once,
  keeps earlier snapshots, and notes "refetch: <reason>" in the manifest.
- **Missing sources row went unnoticed (2026-11-06).** The 2026-02 `annex_a` row was
  overwritten while editing URLs, leaving its snapshot with a `source_name` no row named.
  The row was restored, and `check` now flags any manifest `source_name` under a list's
  raw folder that has no row in that list's sources file.

- **Press release Table 3 is parsed leniently, for the cross-check only (block 3).** Its stray
  `;` and missing spaces are read through and logged; no stored value comes from it.
- **Woodgrove's lease-table name recovered from the first-column strip (block 3).** Ported from the
  PoC. The recovered name must be a 2-room Flexi project in the supply table, and a block that
  starts without a name of its own (from its cell or the strip) fails the run.
- **Logged-only tables that break are downgraded, not re-parsed (user, 2026-11-06).** If a
  logged-only table (role `logged_only`) breaks on a format change, its reader is replaced by
  a "present, not parsed" log entry instead of new parsing code. The CCA lease table
  (2026-11 Annex A, Table A(1)(j)) is handled this way from the start: its presence is
  logged and nothing in it is read. Caveat: the 2-room Flexi lease table is logged-only but
  also carries the plan's page-break check (a label carried across a page break fails the
  run), so downgrading it would drop that check; ask before doing so.
- **Header-to-column mapping by position (block 3).** `geometric_headers` in
  `pipeline/extractors/common.py` assigns header words to the data columns under them; used
  for the supply table and the comparables tables in every release.
- **'▪' crashed the CLI on a Windows console (block 4b).** Printing rate-page project cells to
  a cp1252 console raised UnicodeEncodeError. `cli.main` now sets stdout/stderr to
  `errors="backslashreplace"`: such characters print as escapes, data files are unaffected.
- **Backslashes in shell heredocs (block 4b, tooling).** A Python edit script passed through
  the Bash tool turned an escaped `\x00` into a real NUL byte in `pipeline/documents.py`. It
  was found and fixed before any run; files with regexes or escapes are now edited with the
  editor tool, not scripts. It happened once more in block 4c: a line-continuation backslash in
  the parity test was dropped (the line still parsed); fixed in the editor.
- **What counts as filled for the site slots (block 4c).** Until block 5 validates site data,
  site_location is filled when every roster project has lat and lon in site_locations.csv,
  and site_plan when every roster project has site_plan_units rows. Both are header-only, so
  every release exits 2 (not ready for site build) for now.
- **Outline centroid when OneMap has no result (block 5b, user 2026-11-06).** settings.yaml
  `site_location_checks.no_onemap_result: osm_outline_centroid`. Only when OneMap has no
  exact-name result for a project, its point is the area-weighted centroid of its OSM outline,
  rounded to 6 dp, with location_method `osm_outline_centroid`, and the notes say why and when
  OneMap was searched. It must pass the inside-the-outline check; a concave outline that puts
  it outside stops `locate`. Each `locate` run asks OneMap again for any empty cached search
  (overwriting that cache file), so the project switches to the OneMap rule once listed; a
  confirmed fallback row that switches has confirmed_by / confirmed_on cleared for
  re-confirmation. `run` checks the point is still the centroid and, unless frozen, that the
  cached search is still empty. Plantation Dew's centroid is 1.352135, 103.733142, inside
  way/1321722710.
- **Point note first, hand notes after "; " (block 5, user 2026-11-07).** notes in
  site_locations.csv start with locate's "Point: <case>." and the user's notes follow after
  "; ", as in the June merge. locate replaces only the point note, in place (it ends at the
  first "." followed by the end, a space or ";", so a case may contain neither ". " nor ";",
  and locate refuses one that does). This replaces the same day's "hand note, then Point" order,
  which would have dropped text after the point note on a rerun. Before that, a hand note
  blocked the point note altogether.
- **road_check_exceptions (block 5, user 2026-11-07).** A site_locations column the user fills,
  `road=reason` parts separated by `|`. A failing bounding road listed there is reported as
  `exception` with the reason (never `pass`) and doesn't stop `locate`; `run` passes it with
  the detail starting "exception: ". A road not in bounding_roads, a repeated road or a part
  without a reason stops. Failures now say which kind: "road not found in OSM" or "road too
  far" (with the distance). An exception on a road that passes is reported as not needed.
- **Tooling slip (block 5, 2026-11-07).** The panel_facts "not yet approved" marker was flipped
  with a one-line `sed`, against the editor-only rule; the diff was checked (one line changed).

## Wrong assumptions

- **"fetch exits 2 for a missing manual file" (block 5, 2026-11-07).** I reported that
  `fetch 2026-02` exited 2 because the preview was never saved. fetch has never counted manual
  rows; its exit code is 1 only for a failed download. The 2 came from an `ls` of a folder that
  doesn't exist, run in the same shell command.

- **A test assumed June's sites would stay blank (block 5, 2026-11-07).**
  `test_sites_missing_everything_else_filled` copied the real site_locations.csv and expected
  June's site slots missing; the sign-off made it fail, found by the full suite run before the
  merge into main (I hadn't rerun the suite after confirming). The test now empties both site
  files itself. The merge was undone (it was local and unpushed) until the fix is committed.

- **A lon/lat shoelace centroid is exact enough as is (block 5b).** On raw coordinates
  (~103.8) the cross products lost about 4 cm, enough to change the 6th decimal of a point.
  `geo.centroid` now works relative to the outline's first vertex.

- **Policy pages are plain HTML.** HDB's Modes of Sale page needs `js_page`; check the
  saved HTML has its tables before trusting an `html` row.

- **Brochures as the site-plan source.** Superseded mid-block 1: site plans now come from
  Flat Portal images saved by hand (`kind=manual`). The 2026-06 brochure rows remain only
  so the existing snapshots keep a `source_name`.

- **"White flats as their own flat-type rows" (settled decision).** Annex A doesn't print White
  rows; see Issues. Replaced by an option on the base rows.
- **Annex A table letters are stable.** They shift with the project count.
- **Floor areas are whole numbers.** Bayshore Sails (Nov 2026) prints ranges.
- **The local plan copy is current.** The user updated Decisions > Brochures in the Claude Doc
  (June site plans from the saved brochures); `.claude/plan.md` still says "Brochures: not
  used" as of 2026-11-06.
- **2-room Flexi variants can be inferred from prices.** An exact price match isn't HDB
  printing the type; see Issues.

- **"pypdfium2 isn't installed" (block 3 plan).** It is installed in the `bto_visualiser` env; the
  check ran with the base Anaconda `python`, which is first on PATH. Use
  `envs/bto_visualiser/python.exe` (or activate the env). pypdf was added and pinned anyway,
  as approved, for the test fixtures.
- **"pdfplumber returns HDB's curly quotes as U+FFFD" (block 4a).** The terminal (cp1252) showed
  `“5-room/3Gen”` as `�5-room/3Gen�`, and the first quote matcher was written to treat U+FFFD
  as a quote mark. Printing the code points showed a real U+201C. The matcher now treats only
  real quote marks (' " ‘ ’ “ ”) as equal. Check code points, not terminal output.
- **"The env's python.exe is enough for the smoke test" (2026-11-24).** Called directly, without
  activating the env, Playwright raised "driver executable not found" (it looks under
  CONDA_PREFIX). `conda run -n bto_visualiser python -m pipeline build-site` passed.
- **Fixtures would be about 1 MB in total (block 3 plan).** Single-page excerpts each embed their
  fonts, so the June Annex A pages and press release body are about 750 KB on their own.
- **"A panel fact's display format says what JSON type its field is" (block 6; found
  2026-11-29, panel gap G1).** A field can be named by several facts with different formats
  (comparable_k by a text sentence), and the last one won. Types now come from slots.yaml, once
  per column.
- **"Different as_at dates are all kept" meant the page shows them all (block 6; found
  2026-11-29, panel gap G3).** The history belongs in the tables; the page needs one date.
  November's panel drew four copies of each rate table under the first copy's Provisional
  badge.
