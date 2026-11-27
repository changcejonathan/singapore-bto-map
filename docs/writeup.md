# Mapping Singapore's BTO launches from HDB's own documents

A data project that turns scattered public housing publications into a checked, static map.
Numbers marked like this [A1] are computed from the repository; the appendix lists the file
or command behind each.

> **[Screenshot or short screen recording of the live site goes here:** the island view with
> the November 2026 projects, then one project's panel open with its walk route.**]**

## The problem

Several times a year the Housing & Development Board (HDB) launches a Build-To-Order (BTO)
sales exercise: thousands of new flats across a handful of projects. Someone deciding where
to apply has to piece the facts together from a press release, PDF annexes, a flat portal
behind a queueing system, a rate page that updates three times a day while applications are
open, and policy pages that change on their own schedule.

The facts also change through each exercise's life. A preview comes first, with approximate
information. Launch day brings prices, sizes, waiting times and site plans. During the
application week the counts of applicants move, and after closing they become final. A
useful map has to know which stage each exercise is at and show the matching facts, with
nothing invented to fill gaps.

The site built here covers three exercises (February, June and November 2026): 20 projects
and 19,608 flats [A1]. For each project it shows the location and site outline, flat types
with sizes, price ranges and waiting times, HDB's printed resale comparables beside a resale
price level computed from transactions, the walk to the nearest MRT exit, the project's
classification and its rules, and the application rates. It deliberately shows no scores,
rankings, forecasts or personalised prices.

## The data, and what made it messy

| Source | What it gives |
|---|---|
| HDB press releases and annexes (PDF) | Projects, flat supply, prices, floor areas, waiting times, HDB's resale comparables, income ceilings, financing rules |
| HDB site plans (Flat Portal images, or sales brochures for older exercises) | Blocks, units per block, bounding roads |
| HDB rate pages | Applicants per flat type and applicant group |
| HDB policy pages | Classification rules, grants, allocation quotas |
| data.gov.sg | Resale transactions since 2017, MRT station exits, URA planning areas |
| OpenStreetMap | Site outlines, footpaths, expressways and waterways |

Every source is saved as a snapshot before anything reads it: 95 files, about 406 MB [A2].
The difficulties were mostly about trusting what had been read.

- **A page break moved one project's prices onto another.** In the proof of concept, a
  project-name cell that started at the bottom of one page came back empty, and carrying the
  previous name forward silently credited Woodgrove Acres' prices to Sembawang Brook. Nothing
  errored at the time. The pipeline now checks every table against the text printed around
  it and fails on any label carried across a page break.
- **Layouts drift between exercises.** Annex table letters move with the number of projects
  (the 2-room Flexi table is A(1)(h) in February and A(1)(i) in June). Income ceilings sat in
  Annex C in October 2025 and Annex B in 2026. November's supply table came back from the
  PDF parser with 13 columns and a four-row header whose labels don't sit over their data,
  where February and June had seven. Columns are now found by the position of header words,
  and documents by what they say, never by their letter.
- **Small format changes.** The rate pages switched the separator between town and project
  from "-" to "▪". November added a Community Care Apartments table with no applicant group.
  Floor areas that had always been whole numbers became ranges ("38 - 40").
- **Facts that aren't rows.** White flats appear only as a price-reduction note, not as rows
  with their own supply, so they are stored as an option on the base flat type rather than
  invented as rows. HDB's 2-room Flexi "Type 1 / Type 2" labels are not printed in the supply
  table; the proof of concept inferred them by matching prices, which was dropped as an
  inference rather than a printed fact.
- **Sources that move or disappear.** HDB had retired a whole URL scheme, so links printed
  inside older annexes return 404. One policy page is built in the browser and saves as an
  empty shell without a headless browser. The site plans for February and June 2026 came
  from HDB's sales brochures; third-party copies were rejected because they were re-encoded
  web resizes.
- **Data that changes after the fact.** data.gov.sg adds late registrations to past months
  (October 2026 grew from 2,001 to 2,174 sales between two snapshots [A15]), so a resale level can change
  between two downloads. Tengah, a new town, has no resale transactions at all, so its
  projects' levels are blank with the reason given, not borrowed from a neighbouring town.
- **Geometry.** Eight of the 20 OpenStreetMap outlines are wound anticlockwise [A3], which made
  the map library draw them as "the whole globe except the site".

Every one of these is recorded as found in `docs/LEARNINGS.md`.

## The pipeline

```mermaid
flowchart LR
  subgraph Sources
    H[HDB documents<br/>and rate pages]
    P[HDB policy pages]
    G[data.gov.sg]
    O[OpenStreetMap<br/>via Overpass]
    K[By hand:<br/>site-plan tables,<br/>keyed policy,<br/>sign-offs]
  end
  H & P & G & O --> F[fetch:<br/>snapshots +<br/>manifest]
  F --> S[slots:<br/>extract by<br/>signature]
  K --> S
  S --> T[release tables<br/>+ versioned policy]
  T --> D[derived:<br/>resale levels,<br/>outlines, walks]
  D --> C{every check<br/>passes?}
  C -- no --> X[stop and report]
  C -- yes --> Z[freeze when closed:<br/>byte-for-byte rebuilds]
  C -- yes --> W[build-site:<br/>static JSON +<br/>smoke test]
```

**Release states.** Each exercise has a `status.csv`, a log of state changes (preview,
launched, closed) that only moves forward. The state decides which information must be
present before the exercise can appear on the map: preview cards in preview; the roster,
supply and pricing, comparables, site plans, locations and policy at launch; final
application rates at close. Only two things may be logged as missing instead, each with a
written reason: a site plan that no longer exists, and final rates HDB never publishes.

**The information catalogue.** Each kind of information is a "slot" (13 of them [A4]) defined
by a recognition signature (the stable core of a table title plus its column structure) and
validation rules. Because extractors find information by what it is, HDB moving a table to
another annex doesn't matter, and a genuinely new layout breaks one extractor loudly rather
than producing wrong numbers quietly.

**Versioned policy.** Policy changes about once a year, so it is stored as versions, each
with an ID and dates, and every exercise is mapped to the version it was sold under. Income
ceilings are extracted from each exercise's administrative annex. Four other domains change
rarely and live on web pages HDB keeps redesigning, so they are keyed by hand, each value
with the exact sentence it came from, which a check finds in the saved page. There are 6
versions across 5 domains, from 98 keyed rows and 15 confirmed mappings [A5]. November 2026's
transition (new ceilings applied by the date of a buyer's eligibility letter) is recorded as
a cited exception, because no launch document states it.

**Derived tables.**
- *Resale level:* same-town sales in the 12 months before launch, using the flats with at
  least 85 years of lease left (then 75), with at least 20 sales required. Where that fails,
  an all-ages reference figure is shown, clearly labelled, or nothing.
- *Walk to MRT:* see the OpenStreetMap section below.
- *Site outline:* from OpenStreetMap.

**Gates and freezing.** `run` exits 0 only when every check passes and every required slot
is filled. Once an exercise closes and passes, `freeze` copies its tables and the list of
input snapshots it read. From then on every rebuild must reproduce the frozen files byte for
byte from those pinned inputs, so an exercise's published figures can't drift.

## Validation

| What | How | Result |
|---|---|---|
| Launch extraction | Unit counts summed from the annex against the press release's total | Exact for all three exercises: 4,692, 6,952, 7,964 [A1] |
| Site plans | 290 transcribed block rows summed per project and flat type against the annex | Exact both ways; home-ownership totals equal the press release for all three [A6] |
| Proof-of-concept parity: launch tables | June 2026's tables against the PoC's validated output, as a permanent test, on the committed tables and on a fresh extraction | Every unit count, floor area, price, waiting time and comparable identical: 7 projects, 28 flat-type rows, 21 comparable rows (17 with a printed range). Two deliberate differences: no inferred 2-room Flexi type, and "no subsidy recovery" moved to its own column [A16] |
| Proof-of-concept parity: outlines and resale | June 2026's derived tables against the PoC's, as a permanent test | 7 of 7 outlines and 145 resale fields identical; 3 deliberate differences [A7] |
| Rates | Units on every rate-page row against the supply table, pooled as HDB pools them | Exact; final rates' date must equal the close date in status.csv |
| Frozen rebuilds | Every `run` of a frozen exercise compares with its frozen files | Byte for byte for all three: 199, 207 and 222 checks pass [A8] |
| Tests | Unit and golden tests, no network | 413 pass [A9] |
| Browser smoke test | Every panel of every exercise, toggling, keyboard, filter, a preview, tiles live and blocked, a 390 px phone | 103 checks pass [A10] |
| Resale level | Computed medians against HDB's printed comparables | 34 of 42 inside HDB's range; all 8 outside are explained in writing, and recomputing them found no error in a level. Woodgrove Acres (3) and Bayshore Sails: HDB's comparables are newer or older than the town-wide 85+ tier. Tampines Bliss (2) and Kim Keat Crest: the sales matching HDB's printed attributes, or on the street nearest the site, are a cheaper subset of the town's. Sembawang Anchor: only partly explained, by location [A11] |
| Human sign-off | Check maps of every outline, point, route and exit; every policy mapping; every line of wording | 20 of 20 locations confirmed, 15 of 15 mappings, 109 of 109 wording rows [A12] |

Some checks were added because something got through. For example, a pattern for HDB's
comparables note once started at a "#" in a column header and swallowed a whole table into a
text field. Every check still passed, and it was found only by reading the output. A rule now
rejects any note containing prices or header words, and a regression test rebuilds the old
behaviour to prove the rule catches it.

## The OneMap-to-OpenStreetMap pivot

The proof of concept and the first production build located sites and routed walks with
OneMap, Singapore's government mapping service. Before going public, its Terms of Use were
read: clause 3 bars storing or publishing its data beyond a narrow licence. 19 of the 20 site
points and every walking route on the map were OneMap output; the twentieth point, Plantation
Dew, which OneMap couldn't find, was already the centre of its OpenStreetMap outline [A17].
A first decision, on 8 November 2026, was to publish the OneMap output and accept the risk.
It was reversed the next day (9 November): rebuild points and walks from OpenStreetMap, whose
licence (ODbL) permits publication with attribution, and keep OneMap only as live street
tiles shown with its logo.

A first comparison of OpenStreetMap walks with the OneMap walks they would replace showed a
median absolute difference of 11.7% in whole-walk distance, and one walk detouring 10 km. The
cause was specific: the standard OSMnx walking filter drops every cycleway, and Singapore's
park connectors, including their signalised crossings, are mapped as cycleways open to
people on foot.

Before rerunning with those cycleways added, acceptance criteria were fixed:

1. the median absolute difference in whole-walk distance is at most 10%;
2. every walk differing by more than 20%, or switching station, is explained from the map;
3. no walk crosses an expressway or water without a mapped bridge or underpass.

The rerun brought the median to 2.5%, but criterion 3 failed for one site with a stream
running through it: the nearest path was on the far bank with no bridge mapped. That led to a
general rule rather than a one-site patch: a walk starts at the nearest path reachable
without crossing a barrier. All three criteria then passed: the median absolute difference
was 2.5%, 4 walks differed by more than 20% and 2 switched station (all explained), and no
walk crossed a barrier [A13]. The switch was held until they did. The published minutes
moved by -2 to +4, and 17 of 20 by at most 1.

The walking speed is stated, not tuned: 80 m a minute, the pace implied by LTA's Transport
Impact Assessment Guidelines, which treat 400 m as a 5-minute walk. Across the 20 sites the
median walk is 10 minutes (797 m), ranging from 1 to 32 minutes [A14]. February and June
were then re-frozen: against their first freezes, only the walk table, the input list and
the freeze notes changed. November, which had not been frozen yet, was frozen for the first
time [A18].

## Design decisions and trade-offs

- **Facts, not judgements.** No composite score or ranking. The cost is that the map won't
  tell anyone which project is "best"; the benefit is that every number on it traces to a
  page.
- **Blank rather than plausible.** A missing value stays blank with its reason. Tengah's
  resale level is blank, not borrowed from a neighbour. 12 of 62 resale rows show no figure,
  each with its reason on the page: 6 with too few comparable sales, Tengah's 5, and 1
  Community Care Apartment, which has no resale market [A11].
- **Keyed versus extracted policy.** Writing extractors for pages HDB redesigns every few
  months would cost more than keying a few dozen values by hand. Keyed values carry their
  quoted sentence, and a check finds each quote in the saved page.
- **The site point is the middle of the outline**, not the edge nearest the station. In a
  comparison on June's seven sites, edge starts made every walk shorter, by up to 9 minutes
  for one, but "from the middle of the development" is easier to explain and doesn't flatter
  large sites. Start gaps over 100 m
  are flagged for review; 6 of 20 are [A14].
- **Freeze rather than refresh.** A closed exercise's figures are fixed to their snapshots,
  so a later data.gov.sg revision can't change them. The cost is that an exercise is
  re-frozen only by a deliberate, logged decision.
- **Signatures over positions.** Recognising tables by content makes the pipeline more work
  to write, but HDB's documents have already moved information between annexes.
- **A person in the loop where judgement is needed.** Locations, walks, policy mappings and
  wording all need a human sign-off. The build won't show an exercise whose locations or
  mappings aren't confirmed, and a build for publishing refuses unapproved wording.

## How it was built

I worked with two AI tools. Claude Code, an AI coding agent, wrote most of the code: the
pipeline, the tests, the page and the smoke test. It also did first-pass checks of
documents, surveyed where information sits in HDB's documents, and proposed fixes when
checks failed. Claude, a chat assistant, assisted me with transcribing my plans: it drafted
the plan document and the instructions for each block according to my instructions, and
reviewed Claude Code's reports with me.

What I did:

- **Set the goal and the design rules**: displayed facts only, no personalisation, no
  forecasts, static data, no policy written as code, never invent a value.
- **Made the decisions**, choosing between options the tools or I proposed, including the
  reversals: white flats from their own rows to an option on the base rows; dropping the
  inferred 2-room Flexi types; brochures as the site-plan source for past exercises;
  publishing OneMap-derived routes, reversed the next day in favour of OpenStreetMap; and
  changing when releases were frozen.
- **Gathered the sources that had to be saved by hand** (the November site plans, from the
  Flat Portal), chose HDB's sales brochures for the past exercises' site plans, and rejected
  third-party copies.
- **Checked the transcribed site plans** against HDB's totals [A6], and the keyed policy
  values against HDB's pages.
- **Reviewed the check maps and signed off** every site location and walk (twice: once with
  the OneMap walks and again after the switch to OpenStreetMap), the two bounding-road
  exceptions, the wording of every panel line, and every policy mapping [A12].
- **Agreed the acceptance criteria** for the OpenStreetMap walks before the rerun, and held
  the switch until they passed.

Neither tool decided what the map shows or whether a figure was good enough to publish.

## Limitations and next steps

- **Previews can't be built yet.** The page handles a preview, but nothing turns a captured
  Flat Portal preview into its table yet. That is the next task, before February 2027's
  preview. Whether previews carry site plans is still unknown.
- **Rebuilding the tables needs the raw snapshots**, which aren't distributed, partly
  because HDB's documents can't be republished. A fresh clone builds and views the site from
  the tracked tables and data.gov.sg-derived files, but can't rerun an exercise.
- **Sites OpenStreetMap hasn't mapped yet** keep their exercise off the map until they are.
  Showing them as "location pending", or mapping them in OpenStreetMap from permitted imagery,
  is an open decision.
- **Walk times are model figures**: shortest paths on mapped footpaths at a stated pace. They
  can't see unmapped shortcuts, construction closures or waiting at crossings. Two walks use
  unmarked crossings that were reviewed and accepted.
- **Resale levels are town-wide 85+ medians**, so they can sit outside HDB's nearby
  comparables. The 85-year floor can exclude HDB's comparables when they are older (Bayshore
  Sails, about 82 years left) and include older flats than HDB's when theirs are newer
  (Woodgrove Acres, about 92). Elsewhere the town's mix of flat sizes, leases and estates
  differs from the flats HDB printed (Tampines Bliss, Kim Keat Crest, and Sembawang Anchor,
  only partly explained). The rule is kept as it is (decided 2026-11-26); the panel shows
  both figures, each labelled with its basis.
- **Raw-file storage and hosting** are still to be decided, as is the amenities extension
  (supermarkets, hawker centres, schools, healthcare) as a separate derived stage.

## Appendix: where each number comes from

All figures were computed on 2026-11-27 in the private development repository, from the
commit that was exported as this public repository. `python dev/writeup_numbers.py`
recomputes every figure that comes from files (its sections are headed by these A-numbers);
A7 to A10 come from the commands listed, run inside the activated env. A13 can't be
recomputed from tracked files, A15 needs two local raw files, and A17 and A18 read the
private development history, so they are skipped here. In this repository, tests that need
the raw snapshots or the archived proof of concept are skipped, so A9 and A16 count fewer.

| Ref | Figure | Source |
|---|---|---|
| A1 | 3 exercises; 20 projects (6, 7, 7); 81 flat-type rows (22, 28, 31); annex units 4,692 + 6,952 + 7,964 = 19,608, each equal to `release_total_units` | `data/processed/frozen/<id>/tables/{releases,projects,flat_types}.csv` |
| A2 | 95 manifest rows, 405.9 MB (HDB 56, OSM 30, data.gov.sg 7, OSM Foundation 2) | `data/manifest.csv` (`bytes`, `publisher`) |
| A3 | 8 of 20 outlines wound anticlockwise (positive shoelace area of the exterior ring in lon/lat) | `data/processed/frozen/<id>/derived/site_outlines.csv` |
| A4 | 13 slots, 30 table definitions | `config/slots.yaml` (`slots:`, `tables:`) |
| A5 | 6 policy versions (income ceilings 2, four keyed domains 1 each); keyed rows 3 + 8 + 32 + 55 = 98; 15 mapping rows, 15 confirmed, 1 exception | `data/processed/policy/policy_registry.csv`; `data/curated/*_entries.csv`; `data/curated/policy_mapping.csv` |
| A6 | 290 site-plan rows (57, 89, 144), home-ownership units 4,692 / 6,952 / 7,964; 29 rental rows | `data/curated/site_plan_units.csv` |
| A7 | Outlines same 7; resale same 145, deliberate 3 | `python -m pipeline compare-poc` |
| A8 | 199, 207, 222 checks, all passing, including byte-for-byte frozen comparisons | `python -m pipeline run <id>`; `data/interim/<id>/checks.csv` |
| A9 | 413 passed | `pytest` |
| A10 | 103 PASS lines, 0 FAIL or WARN, with live tiles | `python -m pipeline smoke` |
| A11 | 62 resale rows: 44 at 85+, 6 reference (an all-ages figure), 11 none, 1 blank tier (CCA). The 12 with no figure: 6 none with too few sales (the page's "too few recent sales" sentence), 5 none in Tengah and the CCA, each with a written `blank_reason`. Of 42 pairs with an 85+ median and an HDB range (14, 16, 12): 34 inside, 4 below, 4 above. Outside: Feb Tampines Bliss 3-, 4-room and Kim Keat Crest 3-room (above); Jun Woodgrove Acres 3-, 4-, 5-room (below); Nov Sembawang Anchor 4-room (above), Bayshore Sails 3-room (below) | `data/processed/frozen/<id>/derived/resale_levels.csv` joined to `tables/hdb_resale_comparables.csv`; the explanations in `docs/LEARNINGS.md`, "Resale medians against HDB's printed comparables" (2026-06; 2026-02 and 2026-11), whose figures `python dev/resale_gaps.py` recomputes from the pinned local raw snapshots |
| A12 | 20 of 20 `site_locations` rows confirmed; 2 road exceptions; 41 bounding roads keyed; 15 of 15 mappings with `checked_on`; 109 of 109 `panel_facts` rows approved | `data/curated/site_locations.csv`; `data/curated/policy_mapping.csv`; `config/panel_facts.csv` |
| A13 | Walk validation: median absolute difference 11.7% before the cycleway clause, 2.5% after; one detour of 10 km before; 4 walks over 20%, 2 station switches; minutes moved -2 to +4, 17 of 20 by at most 1 | `docs/LEARNINGS.md`, "Walk validation against OneMap" (aggregates only: the per-project OneMap figures stay out of git under OneMap's terms, so these can't be recomputed from tracked files) |
| A14 | 20 walks; median 10 min, 796.5 m; range 1 to 32 min, 76 to 2,564 m; 14 stations; 6 start gaps over 100 m | `data/processed/frozen/<id>/derived/walk_to_mrt.csv` |
| A15 | October 2026 resale sales: 2,001 in the 2026-10-27 snapshot, 2,174 in the 2026-11-07 one (September 2,240 then 2,239) | `data/raw/datagovsg/resale_prices_2017_onwards.csv` and `resale_prices_2026-11-07T0307.csv`, `month` column (local raw files, listed in `data/manifest.csv`) |
| A16 | June 2026: 7 projects (town, name, classification), 28 flat-type rows (units, internal floor area, price min and max, waiting time), 21 comparable rows, 17 with a printed range (min, max, floor area); MOP looked up through classification equals the PoC's. `pytest tests/golden`: 15 passed (these tests, A7's derived parity tests, and the two checks of the expected values) | `tests/golden/test_poc_parity.py` against `tests/golden/poc_expected/` (written from the PoC's `manual/*.csv`, `web/data/projects.json` and `resale_vs_hdb.csv` by `make_poc_expected.py`); counts from `data/processed/2026-06/{projects,flat_types,hdb_resale_comparables}.csv`; `pytest tests/golden` |
| A17 | Before the pivot: 19 `onemap_search` points and 1 `osm_outline_centroid` (Plantation Dew) | `data/curated/site_locations.csv` at commit `8efd897^` of the private development history (`location_method`), before 2026-11 moved to rule v3 |
| A18 | Against the first freezes, 2026-02 and 2026-06 each changed `derived/walk_to_mrt.csv`, `inputs.csv` and `NOTES.md`; the other 7 files byte-identical; no file added or removed. 2026-11 had no frozen folder before | `data/processed/frozen/<id>/` at commit `fe85a46^` of the private development history (before the unfreeze) against the current files, by git blob hash |
