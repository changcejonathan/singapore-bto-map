# Project panel layout: stress cases and proposal

## Outcome (2026-12-03)

Built on branch `redesign-void-deck`, as the "Void Deck" redesign. The analysis below is kept
as the record of how the layout was chosen. The panel now reads, top to bottom:

1. **Header:** name; classification and town; "{exercise} sales exercise" with the stage
   ("Applications opened {launch_date}" or "Applications closed").
2. **Key facts:** walk minutes with the exit, MOP and subsidy recovery, with what MOP and
   subsidy recovery mean.
3. **Flat types in this project:** one folded block per flat type. Each block is the type's
   whole record, in three sections:
   - sizes and prices
   - application rates, with the Final or Provisional line, its date, the gloss and HDB's
     definition
   - resale prices nearby, with the two-sources caveat, the middle-half gloss and HDB's note

   The type chosen in the header filter opens first; with none chosen, every block starts
   folded.
4. **Walk to the MRT:** distance, where the walk is measured from, the speed basis and the
   map key.
5. **Link:** income ceilings and grants, which now open in their own view instead of
   sitting in the panel.

How this differs from Option C as proposed:
- The overview table of every type's prices was built first, then removed the same day. The
  user said visitors mostly know their flat type already, so the table only repeated the
  blocks' prices. A row of flat-type chips was tried in its place and dropped, because it
  repeated the folded blocks' names.
- The notes block at the panel's foot was dissolved. Each explanation now sits in the section
  it explains.
- The policy tables moved out of the panel entirely, into the exercise view.
- The side column also gained a List | Table switch: an unranked table of every Annex A row in
  the exercise.

The wording proposed in section 4 was approved with the changes recorded in
`config/panel_facts.csv`; `docs/LEARNINGS.md` (Issues, 2026-12-03) has the details.

---

Phase 1 of the panel reorganisation (2026-11-29). Nothing in `web/`, `pipeline/` or `data/`
has changed. Item numbers (H1, F2, R7, ...) refer to `docs/panel_inventory.md`.

Screenshots and mockups are local scratch, git-ignored, in `.claude/panel_review/`:

- `before/`: the current panel, `<case>_{desktop,390}_{first,full}.png` (first = what shows
  without scrolling; full = the whole panel).
- `mockups/`: `mockup_{A,B,C,C_nofilter}.html`, their generator `make_mockups.py` and
  `shots/<option>_{desktop,390}_{first,full}.png`.

## 1. Stress cases (current panel)

Desktop is 1280 × 800 with the panel 380 px wide; phone is 390 × 844. Heights are the panel's
full height in CSS pixels.

| Case | Project | Desktop | 390 px | Screens at 390 |
|---|---|---|---|---|
| Preview | none built; the smoke test's dummy preview | 619 | 884 | 1.0 |
| Launched, provisional rates | none built; November's real provisional rows (5, 7, 9 Nov) shown as a launched release | 5,697 | 5,680 | 6.7 |
| Closed, final rates | Sembawang Anchor (Nov) | 6,479 | 6,462 | 7.7 |
| Closed, final rates, one date | Kim Keat Crest (Feb) | 3,309 | 3,383 | 4.0 |
| Most flat types (6), most blanks | Plantation Dew (Nov) | 6,452 | 6,479 | 7.7 |
| Most flat types (6) | Sembawang Brook (Jun) | 4,614 | 4,609 | 5.5 |
| Longest name; Prime; CCA; balcony variant | Toa Payoh Hillside (Nov) | 5,122 | 5,248 | 6.2 |
| Resale tier reference (4-room) | Lakeview Cascadia (Jun) | 2,500 | 2,550 | 3.0 |
| Tiers reference and 85+; Plus | Merpati Meadow (Nov) | 3,880 | 3,982 | 4.7 |
| Tier none; Plus; pooled rates | Bayshore Sails (Nov) | 5,394 | 5,421 | 6.4 |

Tiers that occur: 85+ (44 flat types), reference (6), none (11), and no tier for the one CCA.
75+ never occurs, so no case can show it.

### What's hard to read, too long, repeated or out of order

**Every project**

1. **Too long, mostly through repetition.** Every flat-type card repeats the same five labels
   ("Indicative price (excluding grants)", "Floor area", ...); every resale card repeats the
   two basis lines; every rate card repeats "Flats in this application category" and
   "Applications received (all applicant groups)". In a five-row project the price cards
   alone are 25 label-and-value rows.
2. **Flat types can't be compared down a column.** Each type is its own card, so comparing
   4-room and 5-room prices means scrolling between cards. On desktop the 380 px panel wraps
   the price range onto two lines ("$156,000 –" / "$203,000").
3. **One flat type is spread over three distant sections.** A 4-room buyer reads its price in
   section 2, its resale level in section 3 and its rate in section 5, thousands of pixels
   apart on a phone. The flat-type filter marks matching cards in yellow but doesn't move or open
   anything, and the mark is colour plus a darker border, with no words.
4. **Repeated facts.** Classification shows twice (H2 and S1); floor area shows twice (F1 and
   F3); the 2-room Flexi resale card sits under two 2-room Flexi price cards with no link
   between them.
5. **Out of order.** Sale conditions (MOP, subsidy recovery) come before prices. Rate cards
   follow HDB's table order (Toa Payoh Hillside: CCA, 2-room Flexi, 4-room), not the price
   section's order, and are titled in HDB's section names ("3-Room and Bigger BTO Flats ·
   4-Room").
6. **Detached notes.** HDB's # note (215–275 characters) sits under all the resale cards,
   away from the HDB figures it qualifies. The rounding note does likewise.
7. **Exercise-level material in every project.** The collapsed policy section (32 grant rows,
   up to 7 ceiling rows, November's ~700-character transition note) is the same for every
   project in a release, and sits at the foot of each project's panel.
8. **No exercise or state in the panel.** Nothing in the panel says which sales exercise the
   project is from, or whether applications are open or closed; only the rate badge carries a
   state.
9. **Narrow label columns.** "MRT exit (shortest walk)" and "Walk measured from" wrap into
   three lines at desktop width ("Exit" / "D").

**Specific cases**

10. **Closed November says Provisional** (gap G3). Every November panel shows "Provisional ·
    Applications as at: 5 Nov 2026, 7 Nov 2026, 9 Nov 2026, 11 Nov 2026" and four undated
    copies of each rate table; the final figures are the last, unlabelled. This is most of
    November's extra length (Sembawang Anchor: 16 rate cards).
11. **Launched (simulated).** The same as 10 with three dates: the reader can't tell which
    card is newest.
12. **Plantation Dew.** All five resale cards say "Too few recent sales..." though the data
    says there are no resales in Tengah at all (gap G2); 3Gen's HDB figure reads "Not
    published" with no way to tell "HDB printed none" from "HDB's annex has no 3Gen row". The
    White-flat notes are fine.
13. **Toa Payoh Hillside.** The longest name (18 characters) fits on one line at both widths:
    names aren't a problem in the real data. The CCA's resale card is a "Not published" and a
    reason; the 2-room Flexi card drops the one comparable sale (gap G1).
14. **Lakeview Cascadia (reference tier).** The 4-room card is a 45-word paragraph where the
    other tiers have a number. Readable, but nothing lines up with the 85+ cards.
15. **Bayshore Sails (Plus, pooled).** "HDB counts these projects together in this row:
    Bayshore Sails and Bayshore Oasis." is clear; it appears on every pooled card (×4 dates).
16. **Preview.** Short and clear. The name shows twice (title and "Project" row), and the
    panel doesn't name the exercise.
17. **390 px.** Nothing overflows sideways, but the sheet is 4–8 screens long, and the first
    screen holds the header, sale conditions and one flat card.

## 2. Three options

All three keep the settled displays exactly as they are (application rates; resale median,
middle-half bar, sale count, window, full range on tap with its note; HDB's comparables beside
the computed level, each labelled with its basis). All three:

- **Put the exercise and state under the name**: "November 2026 sales exercise · Applications
  closed" (new wording), so the panel says where it belongs. Preview keeps its Preliminary
  badge here.
- **Show the rate label and date once**, at the top of the rates: "[Final] Applications as at:
  11 Nov 2026", the newest date only, with earlier dates behind a tap ("Earlier figures: 5 Nov
  2026, 7 Nov 2026, 9 Nov 2026"), each date's tables keeping its own Provisional label. This
  needs your approval (question 1).
- **Move the policy reference out of the project panel** into an exercise sheet, opened from a
  link at the foot of every panel and from beside the exercise toggle: "Income ceilings and
  grants for this exercise". It holds E1–E6 and A10, and never sits beside a price. The rate
  definition (A12) stays with the rates.
- **Split price ranges into From and To columns** so the figures line up down the column for
  every flat type (question 4).
- **Show blanks as words**: "Not published" (or the stated reason) in the column where the
  figure would be, muted and italic. Never a dash, never 0, never an empty cell.
- **Use tabular figures, right-aligned**, in every column of numbers.
- **Leave a reserved place for amenities** (dashed box in the mockups; not built), next to the
  walk.

Mockups use Toa Payoh Hillside (November 2026: Prime, CCA, a balcony variant, tiers 85+ and
reference and none, a missing HDB row, final rates). Proposed wording has a dotted underline.

### Option A: Tidied sections

The current order and sections, made shorter and comparable.

- **First view, no scrolling.** Name, classification and town, exercise and state; sale
  conditions (MOP, subsidy recovery and their definitions); the start of the price table
  (about 3 of 5 rows at 390 px). Why: least change from today, and the flats are reached
  sooner than now.
- **Two axes.** Project facts in their own sections (sale conditions, walk); per-flat-type
  facts as one table per topic, flat types down the rows, in the same order in every section
  (Annex A order). The filter marks the matching rows with a bar at the row's start and a
  text tag, and opens nothing.
- **Behind a tap.** Full range (settled), earlier rate dates, the exercise sheet.
- **Labels.** Once per panel, in the header and at the head of the rates.
- **Hierarchy.** 20 px name; 16 px section headings over a hairline; 14 px table text; 12 px
  notes and bases. One price table: Flat type | From | To | Number of flats, with internal
  area and waiting time as a small second line under the type.
- **390 px.** Single column; the table keeps four columns (it fits at 390); resale pairs stack
  HDB above "Calculated here".
- **Amenities.** A section after the walk.
- **Length.** Toa Payoh Hillside: 2,994 px desktop, 3,197 px at 390 (3.8 screens, from 6.2).
- **Weakness.** A 4-room buyer still reads three sections to see everything about 4-room.

Screens: `mockups/shots/A_desktop_first.png`, `A_desktop_full.png`, `A_390_first.png`,
`A_390_full.png`.

### Option B: Topic tabs

A fixed header with three key facts, then tabs: Prices | Resale nearby | Application rates |
Walk.

- **First view.** Name, classification, town, exercise and state; three facts in boxes (the
  shortest walk with its exit; MOP; subsidy recovery) and their definitions; the tab row; the
  price table. Why: the most-asked facts at once, each topic one tap away.
- **Two axes.** Project facts in the header boxes and the Walk tab; per-flat-type facts in
  the Prices, Resale and Rates tabs, flat types down the rows. The filter marks rows in every
  tab.
- **Behind a tap.** Every tab but the first (a whole topic), full range, earlier dates,
  exercise sheet.
- **Labels.** Rate label and date at the top of the Rates tab only.
- **390 px.** Four tab labels fit in one row at 390 (checked); the header boxes take three
  columns.
- **Amenities.** In the Walk tab, which would become "Getting around".
- **Length.** About one screen per tab.
- **Weakness.** Tabs hide whole topics, and fail the tap-to-reveal test: resale and rates
  aren't hard to understand, they're just elsewhere. A user who never taps "Resale nearby"
  never sees the resale level. Also the least like today's page, and a 4-room buyer still
  switches tabs to see one flat type.

Screens: `mockups/shots/B_*.png` (the other tabs are drawn faded below the first, for review).

### Option C: By flat type (recommended)

A header with the key facts, an overview table of every flat type, then one block per flat type
holding everything about that type, then the walk.

- **First view.** Name, classification, town, exercise and state; three key-fact boxes (walk
  with exit; MOP; subsidy recovery) with their definitions; the overview table of every flat
  type with From, To and Number of flats. Why: these answer "where, on what terms, which
  flats, for how much" before any scrolling, and the overview lets a reader compare every
  type's price down one column. At 390 px the overview's five rows and the header fit the
  first screen (`C_390_first.png`).
- **Two axes.** Whole-project facts at the top (header boxes) and the foot (walk, amenities,
  exercise link). Per-flat-type facts in one block per flat type (not per Annex A row), in
  Annex A order: its sizes and variants as rows (floor area, internal area, From, To,
  flats), waiting time, the resale pair (HDB printed | Calculated here), and the
  application-rate table for that type. A HDB rate row covering two types (5-Room/ 3Gen) shows
  in both blocks, with its existing "HDB counts 5-room and 3Gen together in this row." line.
- **Flat-type filter.** With a type chosen, its block moves to the top of the blocks, opens,
  and carries a "Matches the flat-type filter" tag (words, not only colour); its overview rows
  are marked with a bar and tint. The other blocks collapse to one line each (name and its
  From–To price) and open on tap. With "All flat types", every block is open
  (`C_nofilter`). Collapsing is filtering, not hiding something hard to read.
- **Behind a tap.** Full range (settled); other flat types' blocks only while a filter is set;
  earlier rate dates; the exercise sheet.
- **Labels and dates.** "[Final] Applications as at: 11 Nov 2026" once above the blocks; each
  block's rate heading repeats only the badge ("Application rate for 4-room [Final]") so the
  label stays beside the figure without the date on every row. Preview: the Preliminary badge
  and sentence in the header, as now.
- **Blanks.** In the column or line where the figure belongs: "Not published", or the stated
  reason (HDB printed no nearby examples; CCAs have no resale market).
- **Hierarchy.** 20 px name; 13 px status line; 16 px "Flat types in this project"; 15 px
  flat-type block names inside a bordered block (the open or matching block has a darker
  border); 13 px sub-headings (Resale prices nearby, Application rate for ...); 14 px table
  text with right-aligned tabular figures; 12 px bases and notes. HDB's note and the rounding
  note follow the blocks once, as now.
- **390 px.** The overview table fits in four columns. In a block, the resale pair stacks
  (HDB above "Calculated here"); the rate table is two columns, as now.
- **Amenities.** A section after "Walk to the MRT", which together become the project's
  "Getting around" part; reserved in the mockup.
- **Length.** Toa Payoh Hillside with the 4-room filter: 2,156 px desktop, 2,275 px at 390
  (2.7 screens, from 6.2); with no filter: 3,294 / 3,414 px (4.0 screens).
- **Why recommended.** It answers the reader's real question (what about the flat I want?)
  in one place, uses the existing filter to shorten the panel, keeps a comparison table at the
  top, and hides nothing a reader needs to tap to understand.
- **Weaknesses.** The overview repeats each type's price range (shown again inside its
  block); prices and rates per type no longer sit in one long list. Pooled rate rows can
  appear in two blocks.

Screens: `mockups/shots/C_*.png` (4-room filter) and `C_nofilter_*.png`.

## 3. Where every item goes

"Header" = under the name; "boxes" = the key-fact boxes; "sheet" = the exercise sheet;
"block" = the per-flat-type block (C). "Same" = unchanged in place and form.

| Item | Option A | Option B | Option C |
|---|---|---|---|
| H1 name | Header | Header | Header |
| H2 classification + dot | Header | Header | Header |
| H3 town | Header | Header | Header |
| new: exercise and state | Header | Header | Header |
| S1 classification row | Dropped (repeats H2) | Dropped | Dropped |
| S2 MOP | Sale conditions | Boxes | Boxes |
| S3 subsidy recovery | Sale conditions | Boxes | Boxes |
| S4, S5 definitions | Under sale conditions | Under boxes | Under boxes |
| F1 type, variant, area | Price table row | Prices tab row | Overview row; block size row |
| F2 price range | Price table, From / To | Prices tab, From / To | Overview and block, From / To |
| F3 floor area | In F1 (no separate row) | In F1 | Block size row |
| F4 internal area | Second line under type | Second line | Block size row, second line |
| F5 number of flats | Price table column | Prices tab column | Overview and block column |
| F6 waiting time | Second line under type | Second line | Block line |
| F7 lease (CCA) | Note under type | Note under type | Overview note and block note |
| F8 White option | Note under type | Note under type | Block note |
| F9 price note | Under price table | Under Prices tab | Under overview |
| R1–R4 HDB comparables, basis, none, missing | Resale pair, left | Resale tab, left | Block resale pair, left |
| R5 HDB's note | Under resale section | Under Resale tab | Under the blocks |
| R6 "Calculated here" | Resale pair, right column heading and basis | Same | Same |
| R7–R12 tiered level, bar, count, full range (tap) | Resale pair, right | Resale tab | Block resale pair, right |
| R13 rounding note | Under resale section | Under Resale tab | Under the blocks |
| R14–R16 too few, comparable sales, reference | Resale pair, right | Resale tab | Block resale pair, right |
| R17 resale note | Above the pair | Above the pair | Block, above the pair |
| R18 blank reason | Resale pair, right | Resale tab | Block resale pair, right |
| W1 walk minutes | Walk section | Boxes and Walk tab | Boxes and Walk section |
| W2 distance | Walk section | Walk tab | Walk section |
| W3 exit | Walk section | Boxes and Walk tab | Boxes and Walk section |
| W4 measured from | Walk section, full width | Walk tab | Walk section, full width |
| W5 speed note, W6 map key | Walk section | Walk tab | Walk section |
| M1, M2 map | Same | Same | Same |
| A1 badge | Top of rates, once | Top of Rates tab | Above the blocks; badge again on each block's rate heading |
| A2 as-at | Top of rates, newest only | Top of Rates tab | Above the blocks, newest only |
| new: earlier dates | Tap, under A2 | Tap, Rates tab | Tap, after the blocks |
| A3 HDB section title | Rate card title | Rate card title | Small heading inside the block's rate part |
| A4, A5 pooling lines | Rate card | Rate card | Block rate part |
| A6, A7 units, applicants | Rate card | Rate card | Block rate part |
| A8, A9 rates by group | Rate card table | Rate card table | Block rate table |
| A10 rates unpublished | Rates section | Rates tab | Above the blocks |
| A11 no pool | Rates section | Rates tab | Block rate part |
| A12 rate definition | Under rates | Rates tab | Under the blocks |
| E1–E6 policy reference | Exercise sheet | Exercise sheet | Exercise sheet |
| new: exercise sheet link | Panel foot | Panel foot | Panel foot |
| Amenities (future) | Section after walk | Walk tab | After walk |
| V1–V9 preview | Same as now, with the exercise in the header, and V4 dropped (repeats V1) | Same | Same |

## 4. Proposed new wording (for panel_facts.csv, all "not approved")

| id | Text | Where |
|---|---|---|
| `panel_exercise` | {exercise} sales exercise | Header status line |
| `panel_state_launched` | Applications open | Header status line |
| `panel_state_closed` | Applications closed | Header status line |
| `price_from` | From | Price column heading |
| `price_to` | To | Price column heading |
| `flats_overview` | Flat types in this project | C: overview heading |
| `hdb_column` | Printed by HDB | Resale pair, left column heading |
| `rate_type_heading` | Application rate for {type} | C: block rate heading |
| `rates_earlier` | Earlier figures: {dates} | Tap for earlier as-at dates |
| `exercise_reference_link` | Income ceilings and grants for this exercise | Panel foot, toggle |
| `filter_match` | Matches the flat-type filter | C: tag on the matching block |
| `resale_window` | {start} to {end} | Replaces "to" typed in the JS |
| `list_and` | {first} and {last} | Replaces "and" typed in the JS |
| `sqm` | {n} sqm | Replaces "sqm" typed in the JS |
| `tab_prices`, `tab_resale`, `tab_rates`, `tab_walk` | Prices; Resale nearby; Application rates; Walk | B only |

The exercise sheet would reuse `section_policy` and the existing policy rows unchanged.

## 5. Questions

1. **Rates history (gap G3).** The settled display says a provisional or final label and the
   as-at date. Today a closed release shows every date with the first date's label. May the
   panel show only the newest date's tables, with its own label, and put earlier dates behind
   "Earlier figures: ..."? Or drop the earlier dates from the panel entirely (the data keeps
   them)? Either changes what the rates display shows.
2. **Gaps G1 and G2 change what the resale display shows.** G1 restores a dropped sentence
   (Toa Payoh Hillside's one comparable sale); G2 would show Plantation Dew's stated reason
   ("No resale flats in Tengah...") instead of, or after, "Too few recent sales...". Fix in
   phase 2, or as a separate change first? For G2, instead or after?
3. **A missing HDB row (R4) reads "Not published".** For 3Gen and CCA this may mean HDB's
   annex has no row for that type, rather than a figure HDB withheld. I haven't checked the
   annexes, so I haven't proposed new wording. Keep "Not published"?
4. **From and To columns.** Splitting the price range (and in A and B the HDB range) into two
   columns makes types comparable down a column, but changes the printed "$151,000 –
   $192,000" form. Acceptable, or keep the range in one cell?
5. **Key-fact boxes (B, C) repeat the walk and exit** shown again in the walk section. No
   figure is combined or ranked, but it is repetition. Acceptable?
6. **The policy reference leaves the project panel** for an exercise sheet (the brief allows
   it). Should the sheet also say which exercise's mapping applies, which is the same data
   presented once per exercise?
7. **Flagged walks (G4).** The REVIEW flag isn't in the site data. Should flagged walks be
   marked in the panel? That needs a pipeline change (out of this task's scope).
8. **The filter's yellow tint.** Today it's colour plus a border. C adds a text tag; is a tint
   still wanted, given the rule against colours that suggest better or worse?
