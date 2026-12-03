# CLAUDE.md — bto_visualiser

## What this project is

A static D3 map of the whole of Singapore that shows BTO sites in more detail than HDB's own
materials, across each sales exercise's release cycle:

- **preview** (about four months before launch): town, flat types and approximate units,
  marked preliminary. Preview projects are listed, never placed on the map.
- **launched** (launch day to the close of applications): the full launch details, with
  application rates marked provisional.
- **closed** (the day after applications close): the final application rates. The release is
  then frozen.

A toggle switches between exercises: the one in preview plus the three most recent launched
ones (`config/settings.yaml` `toggle`). The map's extent stays fixed when the exercise
changes. Clicking a project opens a panel of displayed facts about it. The audience is anyone
following BTO sites, across all applicant segments, not analysts; every user, technical or
not, must be able to understand the interface.

Built so far: February, June and November 2026, all closed and frozen.

Further reading: `README.md` (setup, quickstart), `docs/runbook.md` (what to do at each
event), `docs/schema.md` (every table and column), `docs/slot_survey.md` (where each piece of
information sits in HDB's documents), `docs/LEARNINGS.md` (issues, workarounds, wrong
assumptions), `docs/writeup.md` (project write-up), `.claude/plan.md` (local copy of the
plan; not in git).

## Design rules (non-negotiable)

1. **Displayed facts only.** Never create composite scores, weighted rankings, indices,
   "best project" labels or any figure that combines two facts into one.
2. **No personalisation.** No user home or work locations, and no net price after grants
   computed for a user.
3. **No forecasts.** Show resale price *levels* only; never predict future prices.
4. **Static data.** All data is precomputed offline into static JSON, and the site holds no
   credentials. The only live requests are OneMap's basemap tiles (and its logo once a tile
   has loaded), with no credentials, and only after the visitor presses "Show street map"
   (click-to-load: nothing contacts OneMap before that); the page must still fully work
   without them. Nothing from OneMap's API is stored or published.
5. **No hard-coded policy rules.** Eligibility, income ceilings, grants, quotas and MOP are
   recorded as data with a source, never written into code as logic. MOP is looked up
   through the project's classification and the release's mapped classification version
   (`pipeline/policy/lookup.py`), never stored per project.
6. **Never invent data.** If a value is missing or ambiguous in a source, leave it blank and
   log it in `docs/LEARNINGS.md`. Do not guess, interpolate or fill from memory. A blank is
   never 0.

## Repository layout

```
config/
  settings.yaml              states, required slots, toggle, resale rule, site point and walk
                             settings, input pins, web links, income-ceiling additions
  slots.yaml                 the information catalogue: slots, signatures, rules, tables
  panel_facts.csv            every panel fact and UI text: source field, wording, approval
  policy_sources.csv         HDB policy pages            -> data/raw/hdb/policy/
  dataset_sources.csv        data.gov.sg datasets        -> data/raw/datagovsg/
  reference_sources.csv      other publishers' pages     -> data/raw/reference/<publisher>/
  releases/<YYYY-MM>/        sources.csv, status.csv (and missing_slots.csv when needed)
data/
  manifest.csv               one row per raw file (tracked, append-only)
  raw/                       snapshots, never edited (gitignored)
    hdb/<YYYY-MM>/{preview,launch,rates}/   hdb/policy/
    datagovsg/   osm/<YYYY-MM>/   reference/<publisher>/
  curated/                   keyed or confirmed by hand: site_locations, site_plan_units,
                             policy mapping and versions, keyed policy entries
  interim/<YYYY-MM>/, policy/   filled slots with provenance, checks.csv, required_slots.csv,
                             run detail (check_map.html is generated and ignored)
  processed/<YYYY-MM>/       release tables          processed/policy/   policy tables
  processed/derived/<YYYY-MM>/   walks, resale levels, outlines
  processed/frozen/<YYYY-MM>/    tables/, derived/, inputs.csv, NOTES.md of a frozen release
  processed/site_inputs/     build-site's data.gov.sg-derived inputs (MRT exits, simplified
                             planning areas, dataset names) and inputs.csv; tracked so a
                             fresh clone builds the site
  cache/                     text/ (PDF text by sha256), osm/ (gitignored)
pipeline/                    cli, acquire, sources, manifest, documents, catalogue, run,
                             required, state, sites, geo, freeze, build_site, smoke_test;
                             extractors/, tables/, validate/, policy/, derived/, clients/osm.py
web/                         index.html, app.js, panel.js, style.css, vendor/ (D3 7.9.0;
                             fonts/: Barlow and Barlow Semi Condensed, SIL OFL, self-hosted),
                             data/ (generated by build-site, gitignored, never hand-edited)
tests/                       unit/, golden/ (PoC parity; expected values in poc_expected/),
                             fixtures/ (+ make_*fixtures.py)
dev/                         review aids, not part of the site (preview_map.html,
                             writeup_numbers.py, resale_gaps.py, public_audit.py)
docs/                        runbook, schema, slot_survey, LEARNINGS, writeup
.github/workflows/pages.yml  tests, build-site --publish --no-live-tiles, deploy web/ to
                             GitHub Pages, then the smoke test against the live site
poc_pipeline/                archived proof of concept, reference only; private archive
                             only (export-ignore: never in the public repository)
```

## Pipeline stages

1. **Sources.** Each release lists its documents in `config/releases/<id>/sources.csv`
   (`name, stage, url, kind, repeat, notes`); policy pages, datasets and reference pages
   have their own lists (reference rows add `publisher`). `kind` is `pdf`, `html`,
   `js_page` (rendered with Playwright, saved as HTML plus a PDF print), `datagovsg` (two API
   calls return the file), `datagovsg_metadata` (one call: the dataset's metadata, whose name
   the licence notice needs, saved as JSON) or `manual` (saved by hand as `<name>_<YYYY-MM-DD[THHMM]>.<ext>`;
   `fetch` only registers it). The Flat Portal is never fetched by script (Queue-it).
2. **Snapshots.** `fetch` saves each URL as `<name>_<timestamp>` and appends its manifest
   row (path, sha256, bytes, URL, time). Files are never overwritten; a revised document is
   a new snapshot, and extractors use the latest one per name. Nothing after this reads the
   live web.
3. **Slots.** Extractors recognise each kind of information by its content (a signature in
   `slots.yaml`: the stable core of a title plus its column structure), never by an annex
   letter, and record file, page, table and extractor version. A format change breaks one
   extractor loudly rather than producing wrong data quietly. Four policy slots are keyed by
   hand with quoted source text (`quote_in_source` checks each quote); income ceilings are
   extracted.
4. **Tables.** Filled slots become the release tables (`releases, preview, projects,
   flat_types, hdb_resale_comparables, application_rates`) and the versioned policy tables.
5. **Derived tables and checks.** Resale levels, site outlines and walks to the nearest MRT
   exit. Every rule in `slots.yaml` and every launch, rates, site and frozen check runs; any
   failure stops the run.
6. **Site data.** `build-site` writes static JSON for the toggle releases.

| Command (`python -m pipeline ...`) | What it does |
|---|---|
| `new-release <id>` | Release config folder with standard rows, and the raw folders |
| `check <id\|policy\|datasets\|reference\|all>` | Validates source lists and status.csv; flags manifest rows with no source row |
| `fetch <id\|policy\|datasets\|reference> [--refetch NAME --reason "..."]` | Snapshots every row with a URL; registers manual saves |
| `policy` | Policy tables, registry and mapping checks |
| `locate <id> [--refetch]` | Proposes site points and OSM outlines, checks bounding roads; never confirms |
| `walk-network <id> [--refetch --reason]` | One Overpass snapshot of the walking network |
| `walk-barriers <id> [--refetch --reason]` | One Overpass snapshot of expressways and water |
| `run <id>` | Stages 3 to 5 for the release at its current state |
| `check-map <id>` | `data/interim/<id>/check_map.html` for review |
| `compare-poc [2026-06]` | June against the PoC, and resale medians against HDB's comparables |
| `freeze <id>` | Freezes a closed release whose run exits 0 |
| `build-site [--no-smoke] [--publish] [--no-live-tiles]` | Site JSON for the toggle releases, then the smoke test |
| `smoke [--no-live-tiles] [--base-url URL [--wait S]]` | The browser smoke test alone; with `--base-url`, against the deployed site once it serves the local build |

## Release states and gates

- `status.csv` is a log (`state, effective_date, evidence, note`): rows are appended, never
  edited, and the current state is the last row. States only move forward; skipping one is
  allowed (February 2026 starts at launched). Dates come from status.csv, never from
  assumptions; a release's folder ID is fixed and its label comes from its launch date.
- Each state requires a set of slots (`settings.yaml required_slots`). `run` writes
  `data/interim/<id>/required_slots.csv` (`filled`, `missing`, `logged_missing`).
- Only `site_plan` (launched, closed) and `application_rates` (closed) may be logged as
  missing (`may_be_logged_missing`), in `config/releases/<id>/missing_slots.csv`, each with a
  reason that is in LEARNINGS.md.
- `site_location` counts as filled only when every project's row is confirmed
  (`confirmed_by`, `confirmed_on`), which only the user does. Policy slots count only when
  the release's `policy_mapping.csv` row is confirmed (`checked_on`).
- `build-site` builds a release only if its last `run` passed every check and no slot is
  missing; the others are listed as not built.
- The Shorter Waiting Time release is not a state.

## Exit codes

| Command | 0 | 1 | 2 |
|---|---|---|---|
| `run` | ready for the site build | a check failed; processed tables not written | every check passed and tables written, but a required slot is missing |
| `policy` | complete | a check failed; `data/processed/policy/` not written | nothing failed, inputs pending (empty keyed file, unconfirmed mapping) |
| `build-site` | every toggle release built | build error, missing wording, smoke failure, or `--publish` with unapproved wording | some releases not built |
| `fetch`, `check` | done | a download failed / a problem was found | — |
| `locate` | every project located and checked, rows written | a check failed (nothing written), or a project has no point (the others written, it left blank) | — |
| `freeze`, `walk-network`, `walk-barriers`, `check-map`, `compare-poc`, `smoke` | done / pass | refused or failed | — |

## Freezing and input pins

- Only a closed release whose `run` exits 0 can be frozen. `freeze` copies its tables to
  `data/processed/frozen/<id>/tables/`, its derived tables to `derived/`, its input list to
  `inputs.csv`, writes `NOTES.md` (freeze date, point rule, walks), and never overwrites.
- From then on the release reads only its pinned snapshots, and every `run` compares its
  rebuild with the frozen files byte for byte; a difference or an unpinned input fails.
- Before freezing, `settings.yaml input_pins` can pin a release to a chosen snapshot
  (data.gov.sg revises past months, so a newer resale snapshot can change a level).
- Closed releases are not re-fetched (repeat rows are skipped unless `--refetch`). Final
  rates cite the earliest final snapshot; later identical ones are logged as confirming.

## OpenStreetMap site points and walks

Site points and walks come only from OpenStreetMap (ODbL). OneMap's API was removed from the
build because its Terms of Use (clause 3) bar storing or publishing its data.

- **Outline.** The site's OSM outline, matched by exact name, from a per-release snapshot in
  `data/raw/osm/<id>/` (pinned by `site_locations.osm_snapshot`). Same-name outlines: an
  `osm_id` already set by hand is kept; otherwise the one candidate every keyed bounding road
  comes within 50 m of; otherwise `locate` stops. A site with no OSM outline stops `locate`;
  no point is invented.
- **Site point, rule v3** (the only rule): the outline's area-weighted centroid
  (`osm_outline_centroid`), or, where that falls outside a concave outline, the point inside
  it farthest from its edges, to 1 m (`osm_outline_inside_point`).
- **Bounding roads.** Every road keyed from the site plan must come within 50 m of the
  outline edge. A genuine plan-versus-OSM difference, reviewed on the check map, is recorded
  by the user in `road_check_exceptions` with a reason and reported as `exception`.
- **Walking network.** One Overpass snapshot per release of the ways passing OSMnx 2.1.1's
  "walk" filter, copied as is into `settings.yaml`, plus cycleways open to people on foot
  (`foot` yes, designated or permissive): Singapore's park connectors are mapped that way and
  OSMnx's filter drops them. Box: each outline padded by 2.5 km; a route within 200 m of the
  box edge is an error, and the walk must be shorter than the start's distance to the edge.
- **Walk.** From the site point to the nearest MRT exit (data.gov.sg exits), shortest path
  on the largest connected part of the network, with the straight start and end legs added
  back, at **80 m a minute**. Source: LTA, Transport Impact Assessment Guidelines (2019), PDF
  p21 ("400m (or 5-min walk) ... 800m (or 10-min walk)") and p23 (160 m, 2 minutes); LTA
  states no speed, 80 m a minute is what those pairs imply.
- **Start rule.** The start snaps to the nearest path its straight start leg reaches without
  crossing an expressway or water (unless mapped as a bridge or tunnel); a skipped nearer
  path is noted in `start_note` and printed by `run`.
- **Crossing check.** No walk may cross an expressway (`highway=motorway`, `motorway_link`)
  or water (rivers, canals, drains, streams, water areas) without a mapped bridge or tunnel,
  checked against the pinned `osm_walk_barriers` snapshot.
- **Review flag.** A start gap over 100 m is a REVIEW line in the run report and on the check
  map; the figure is never changed automatically. Unmarked crossings are shown on the check
  map for the user's review.

## Site build

- `config/panel_facts.csv` is the only source of the page's wording. Every row carries an
  `approval`: `approved <by whom, when>` or `not approved`. Wording is the user's to approve.
- `build-site` fails if a registered fact is missing from the output, or if any data value
  the page looks wording up by (`VALUE_WORDING`) has no wording row: the missing-wording
  check. A plain build prints a NOTE for unapproved rows; `build-site --publish` refuses
  (exit 1, nothing written) while any row is unapproved. Use `--publish` for anything that
  will be published.
- Site inputs (`pipeline/site_inputs.py`): `build-site` reads the MRT exits, planning areas
  and dataset names from the tracked `data/processed/site_inputs/`. Where the raw files are
  present it derives them again and rewrites any that changed ("updated ... (commit them)");
  without them (a fresh clone) it reads the tracked copies. Either way each file's
  `inputs.csv` sha256 must match its manifest row, and the exits must come from the file the
  walks read. Dataset names come from the latest `datagovsg_metadata` snapshot.
- The smoke test (`pipeline/smoke_test.py`) serves `web/` and drives headless Chrome: every
  panel of every release, the fixed extent across the toggle, hash links, keyboard use, the
  flat-type filter, a dummy preview, live OneMap tiles (the filled "Show street map" button
  shown as soon as a project is selected, no request before it is pressed, no cookies or
  tokens, attribution shown, "Hide street map" stops requests), tiles blocked, and a 390 px
  viewport (closing the panel keeps the zoomed map and the button in view). Inside
  `build-site` live-tile failures are warnings; run alone they fail. `--no-live-tiles`
  blocks OneMap on every page and skips the live part, so nothing contacts OneMap (CI).
  `--base-url` runs it against the deployed site, after waiting (up to `--wait`, default
  600 s, Pages' max-age) until every file of the local `web/` build is served there byte for
  byte; CI's post-deploy job uses it with `--no-live-tiles`. Run it inside the activated env
  (Playwright needs `CONDA_PREFIX`).
- Public repository: a single-commit export of `main` (`git archive`; `poc_pipeline/` is
  export-ignored), which `python dev/public_audit.py <export>` must pass with zero hits
  before anything is created on GitHub (runbook section 11). The site is deployed from it
  by `.github/workflows/pages.yml`.
- Attribution: HDB for the launch and policy facts (HDB's documents are not published);
  data.gov.sg datasets with the Singapore Open Data Licence notice, dataset names and access
  dates; "© OpenStreetMap contributors" linking to the OSM copyright page, for outlines,
  points and routes; OneMap's logo and attribution for the live tiles only. Outside links
  (`settings.yaml web.links`) must be a policy or reference source row with a snapshot.
  See `DATA-NOTICE.md`.

## Data conventions

Full detail in `docs/schema.md`.

- `project_id` = `<release>_<TOWN>_<n>`, e.g. `2026-06_BUKIT-MERAH_1`; n counts projects in a
  town in Annex A order. Town is the only key shared by preview, launch and rates.
- Every stored value has a `source_ref`: the snapshot file name, then `p<PDF page index>`,
  a table or a paragraph.
- `flat_type` is one of `2-room Flexi`, `3-room`, `4-room`, `5-room`, `3Gen`,
  `Community Care Apartment`. `flat_variant` is filled only where Annex A's supply row prints
  one (e.g. `with balcony`), never by price matching; 2-room Flexi rows are told apart by
  their printed floor area, which is part of the key.
- White flats are an option on the base rows (`white_option`, `white_price_reduction_sgd`),
  never their own rows. CCAs are their own rows with no resale level.
- Floor areas are stored as printed text plus integer min/max; prices are whole SGD as
  printed, excluding grants; a second price set (e.g. without floor finishes) is logged,
  not stored. `est_wait_months` is text, verbatim (e.g. `39 / 41`).
- Curated site files are keyed by release + project_name; the pipeline resolves project IDs
  from the roster and fails on any name that doesn't match.

## Credentials and outside services

- Credentials live only in `.env` (gitignored; `.env.example` lists `DATAGOVSG_API_KEY`).
  Never print, log, cache or commit one. If a call returns an auth error, stop and tell the
  user; don't retry.
- data.gov.sg: at least 12 s between polls (`datagovsg_polling`). Overpass: the endpoints in
  `overpass_endpoints`, tried in order; the one that answered goes in the manifest.
  openstreetmap.org gets the pipeline's own client name; other hosts a browser User-Agent.
- The pipeline makes no OneMap API calls.

## Working rules

- **Never invent a value.** Blank and logged, never guessed (design rule 6).
- **Snapshot first.** Every source is saved and registered before anything reads it; files
  in `data/raw/` are never edited or deleted, and the manifest is only appended to.
- **Edit code with the file tool**, never with sed, heredocs or edit scripts through the
  shell: they corrupted backslashes twice. Formatters that write files themselves
  (`ruff check --fix`) are fine.
- **Ask before any new kind of external query or API**, however small, and estimate the
  number of calls before any bulk job.
- **A branch per block** (`block-N`, or a named branch per task), merged into main with
  `--no-ff` when the block closes.
- **No commit without the user's approval. Never push.**
- When a check fails (totals don't match, a download is blocked, a table won't parse), stop
  and report; don't work around it silently. Don't retry outside services in a loop.
- Log every issue, workaround and wrong assumption in `docs/LEARNINGS.md` as you go, under
  Issues, Workarounds and Wrong assumptions.
- Generated JSON in `web/data/` is never hand-edited: fix the pipeline and rebuild.
- Confirmations (`confirmed_by`, `confirmed_on`, `checked_on`) and wording approvals are set
  only on the user's explicit instruction.
- The environment is conda (`environment.yml`); add dependencies there, not ad hoc. Run
  commands inside the activated `bto_visualiser` env.
- Ask before adding anything outside the current task's scope.
- `poc_pipeline/` is archived; read it for reference, don't extend it. Tests and commands read
  its expected values from `tests/golden/poc_expected/` (`make_poc_expected.py`), never from
  it directly.
