# Runbook

What to do at each event in a release's life, who does each step, and which command runs.

## Conventions

- **[You]** is the project owner. **[Claude Code]** is the coding agent working under the
  rules in `CLAUDE.md`. Steps marked [You] are decisions, hand-keyed data, sign-offs or
  approvals that Claude Code never makes on its own.
- Every command is `python -m pipeline ...`, run from the repo root inside the activated env
  (`conda activate bto_visualiser`). The browser steps need the env activated, not just its
  python.exe.
- `<id>` is the release folder ID, `YYYY-MM` of the exercise as first announced. It never
  changes, even if HDB moves the launch (October 2026 launched in November).
- Exit codes: `run` 0 = ready for the site build, 1 = a check failed (nothing written),
  2 = checks pass but a required slot is missing; `build-site` 0 = all built, 1 = error,
  2 = some releases not built. Full table in `CLAUDE.md`.
- Nothing is committed without your approval; nothing is ever pushed by Claude Code.
- Anything unexpected goes into `docs/LEARNINGS.md` as it happens.

## 1. New release and preview

About four months before launch HDB previews the exercise on the Flat Portal.

> **Not built yet.** `run` handles only launched and closed releases, and nothing yet turns a
> captured preview into the `preview` table (the planned `data/curated/preview_entries.csv`
> doesn't exist). `build-site` and the page can show a preview, but so far only the smoke
> test's dummy preview has exercised them. The first real preview (February 2027) needs a
> code task first: steps 6 to 8 below are the intended flow, not yet runnable. At the same
> time, check whether the preview pages carry site plans (plan, "Still unverified").

1. [Claude Code] `new-release <id>`: creates `config/releases/<id>/sources.csv` (standard
   rows, blank URLs), an empty `status.csv`, and `data/raw/hdb/<id>/{preview,launch,rates}/`.
2. [You] Save the Flat Portal preview pages by hand (the portal sits behind a Queue-it waiting
   room; scripts never fetch it) as `preview_<YYYY-MM-DD>.<ext>` in
   `data/raw/hdb/<id>/preview/`.
3. [Claude Code] `fetch <id>`: registers the manual saves in `data/manifest.csv`.
4. [You] Approve, then [Claude Code] append the `preview` row to `status.csv`
   (`preview, <date>, preview, <note>`), then `check <id>`.
5. [Claude Code] `check all`: every list valid, no manifest row without a source row.
6. [You] Key the preview cards (town, project name if shown, flat types, approximate units,
   approximate location note, captured date, source_ref). *(Not built: see box.)*
7. [Claude Code] `run <id>`, then `build-site`. Preview projects are listed, badged
   preliminary, and never placed on the map. *(Not built: see box.)*
8. [Claude Code] Report; [You] approve the commit.

## 2. Launch day

1. [You] Give the launch URLs (press release, annexes). [Claude Code] fills them into
   `sources.csv` and adds the `launched` row to `status.csv` (evidence `press_release`; the
   date from the press release's application-period paragraph, not from the page header),
   then `check <id>`.
2. [Claude Code] `fetch <id>`: press release, annexes and the first rate page (a `js_page`,
   saved as HTML and a PDF print).
3. [You] Save each project's site plan image from the Flat Portal as
   `site_plan_<project>_<YYYY-MM-DD>.<ext>` in `data/raw/hdb/<id>/launch/`, with a
   `kind=manual` row per site plan in `sources.csv`. [Claude Code] `fetch <id>` registers
   them.
4. [Claude Code] `run <id>`. Expect exit 2 at this point (site and policy slots not yet
   filled). Any exit 1 is a real failure: stop and see Recovery.
5. [You] Key the site plans:
   - `data/curated/site_plan_units.csv`: one row per block x tenure x flat type x variant
     (storeys as printed, units, source_ref); rental rows included with tenure `rental`.
   - `data/curated/site_locations.csv`: `plan_ref` and `bounding_roads` (`|`-separated,
     no spaces) per project.
   [Claude Code] `run <id>`: the site-plan sums must equal Annex A per project x flat type
   and the press-release total.
6. [Claude Code] `policy`: extracts the release's income ceilings and checks them against
   the existing versions; proposes `policy_mapping.csv` rows with what was checked against.
   If a release adds a ceiling category, the build stops for [You] to decide (recorded in
   `settings.yaml income_ceiling_additions`).
7. [You] Review each mapping row's `checked_against` and confirm it; [Claude Code] sets
   `checked_on` only on your instruction. `policy` again: exit 0.
8. [Claude Code] Site locations and walks:
   - `locate <id>`: finds each OSM outline, proposes the rule-v3 point, checks bounding roads
     (snapshots go to `data/raw/osm/<id>/`).
   - `walk-network <id>` and `walk-barriers <id>`: one Overpass query each.
   - `run <id>`, then `check-map <id>`.
9. [You] Review `data/interim/<id>/check_map.html`: each outline, point, route, exit,
   REVIEW flag (start gap over 100 m), unmarked crossings and any bounding-road exception.
   Record genuine road differences in `road_check_exceptions` (`road=reason`). Sign off in
   writing; [Claude Code] then sets `confirmed_by` and `confirmed_on` for exactly the
   projects you name.
10. [Claude Code] `run <id>`: exit 0. `build-site`: the release joins the toggle, the oldest
    launched release leaves it (its files stay). If it prints "updated
    data/processed/site_inputs/" (a new MRT exits snapshot, say), those files go in the same
    commit. Then report; [You] approve the commit.

**A site with no OSM outline yet.** `locate` stops for that project and writes the others;
no point is invented, and no outline is drawn from HDB's site plan or from OneMap.
`site_location` can't be logged as missing, so the release stays unbuilt (`run` exit 2,
`build-site` leaves it out) until OSM maps the site.
- [Claude Code] Rerun `locate <id> --refetch` from time to time (one Overpass query each);
  ask before starting a schedule.
- [You] Future decision, open: either (a) show such a project as "location pending",
  listed with no marker as preview projects are, or (b) map the outline in OSM from imagery
  OSM permits (never from HDB's site plan or OneMap). Neither is built.

## 3. The application window

HDB updates the rate page three times a day until applications close.

1. [Claude Code] `fetch <id>`: the rates row is `repeat=yes`, so each fetch keeps a new
   dated copy unless it's identical to the last.
2. [Claude Code] `run <id>`: snapshots with the same as-at date keep the latest provisional
   one; different dates are all kept. `build-site`: rates shown as provisional with their
   as-at date.
3. [You] Approve the commit when you want the snapshot recorded.

## 4. Closing a release

The day after applications close, HDB prints "The Number of Applications Received is as at
11:59pm on <date>".

1. [Claude Code] `fetch <id>`; check the new rate page is final.
2. [You] Approve; [Claude Code] appends `closed, <close date>, rates, <note>` to
   `status.csv`, then `check <id>`.
3. [Claude Code] `run <id>`: the final page's as-at date must equal the `closed` date; the
   earliest final snapshot is cited. Exit 0.
4. [Claude Code] `build-site`: rates shown as final.

If final rates can't be retrieved: [You] decide; [Claude Code] logs it in LEARNINGS and adds
`application_rates` to `config/releases/<id>/missing_slots.csv` (reason, learnings_ref,
logged_on). The release closes with rates "unpublished". Reprints on property sites are
cross-checks only, never a source.

## 5. Freezing

1. [Claude Code] `run <id>` exits 0 for the closed release.
2. [Claude Code] If a newer snapshot of an input exists than the one you want pinned (e.g.
   resale prices), [You] decide and [Claude Code] adds it to `settings.yaml input_pins`.
3. [Claude Code] `freeze <id>`: writes `data/processed/frozen/<id>/` (tables, derived,
   `inputs.csv`, `NOTES.md`); never overwrites.
4. [Claude Code] `run <id>` again: every frozen file must be rebuilt byte for byte and every
   input pinned.
5. [You] Approve the commit.

A frozen release is never re-fetched. Changing it means a deliberate unfreeze: [You] decide,
[Claude Code] pins its inputs, removes the frozen folder with `git rm` (it stays in history),
rebuilds, and freezes again after your review (done once, for the OSM pivot).

## 6. A policy change

Policy is versioned, not stored per release. Past releases keep the versions they were sold
under.

1. [You] Point to HDB's announcement. [Claude Code] adds it to `config/policy_sources.csv`
   and runs `fetch policy` (a new kind of page or host needs your approval first).
2. Income ceilings are extracted from each release's administrative annex: a release whose
   figures differ starts a new version automatically when `policy` runs.
3. Classification rules, financing rules, grant tiers and allocation quotas are keyed:
   [Claude Code] drafts rows in `data/curated/<domain>_entries.csv` with a new `policy_id`,
   each with `source_ref` and the verbatim `quote`; adds the version to
   `data/curated/policy_versions.csv` (`effective_from` only if a captured source states it,
   with its quote) and sets the old version's `superseded_by`.
4. [Claude Code] `policy`: every quote must be found in its snapshot.
5. [Claude Code] Proposes `policy_mapping.csv` rows for the releases the change applies to.
   A transition rule (like November 2026's HFE-date rule) goes in `exception_note`, citing a
   captured snapshot. [You] confirm each row (`checked_on`).
6. [Claude Code] `policy` (exit 0), `run` for the affected unfrozen releases, `build-site`.

## 7. New or changed wording

1. [You] Ask for the change, or [Claude Code] proposes wording for a new value (e.g. a new
   start-point basis) and stops.
2. [Claude Code] Edits `config/panel_facts.csv` with `approval` set to `not approved`.
3. [You] Approve the wording in writing; [Claude Code] records `approved <you>, <date>`.
4. [Claude Code] `build-site`: the missing-wording check fails if a data value has no
   wording row; the smoke test opens every panel. For a build that will be published,
   `build-site --publish`, which refuses while any row is unapproved.

## 8. Recovery

**Overpass down.** `locate`, `walk-network` and `walk-barriers` try each endpoint in
`settings.yaml overpass_endpoints` and save nothing on failure. [Claude Code] reports and
retries once later (Overpass outages of about an hour have happened); no loops. A new
endpoint is a new external service: [You] approve it first.

**data.gov.sg down or slow.** The download needs initiate plus polling (`datagovsg_polling`,
12 s floor). On "not ready after N polls" nothing is saved and the previous snapshot stays
the newest. [Claude Code] reports and retries later, or [You] raise the poll count.

**A format change breaks an extractor.** A signature that doesn't match, or matches twice,
stops `run` (exit 1). [Claude Code] renders the page, records in `docs/slot_survey.md` and
LEARNINGS what changed, and proposes a fix to the signature or extractor; [You] approve it.
Every check must still pass on the earlier releases. A logged-only table that breaks is
downgraded to "present, not parsed" instead of re-parsed, except the 2-room Flexi lease table,
which carries the page-break check (ask first).

**A failing bounding road.** `locate` reports "road not found in OSM" or "road too far" with
the distance. [You] review it on the check map. If the plan and OSM genuinely differ (a road
under construction, a boundary that includes a park), record `road=reason` in
`road_check_exceptions`; it is reported as `exception`, never `pass`. Otherwise the outline
or keyed road is wrong and gets corrected.

**A walk crossing a barrier.** The crossing check fails in `run`. The start rule normally
prevents it; if it still happens, [Claude Code] reports the walk and the barrier, and [You]
decide after looking at the check map. The walk figure is never adjusted by hand.

**A past release whose site plans weren't saved from the portal.** Site plans come from the
Flat Portal. Where they weren't saved there, the site-plan page of HDB's sales brochure (the
same drawing) is keyed instead, with `brochure_<project>` rows (February and June 2026's site
plans came from the brochures). Third-party copies are never used. With neither, [You] decide, and
[Claude Code] logs `site_plan` in `missing_slots.csv` with the reason in LEARNINGS.

**A smoke test failure.** `build-site` stops. [Claude Code] runs `smoke` alone for the full
report. Live-tile failures are warnings inside `build-site` (a OneMap outage must not block a
data build) but failures when `smoke` runs alone. "Playwright driver executable not found"
means the env isn't activated.

## 9. Backup

`data/raw/` (every snapshot) is gitignored and can't be refetched: HDB removes pages, and
data.gov.sg revises past months. [You] keep a copy off the laptop after each fetch, and
before any machine change. The site build doesn't need it: `data/processed/site_inputs/` is
tracked, so a clone without `data/raw/` still builds and views the site. Rerunning
releases does need it.

To check a copy after restoring it:

```
python -c "from pathlib import Path; from pipeline import manifest; r = Path('.'); manifest.verify(r, manifest.read(r)); print('manifest OK')"
```

That compares every manifest row's file and sha256. `data/cache/text/` and `data/cache/osm/`
are rebuildable and need no backup. `data/cache/datagovsg/` is no longer read: dataset names
come from `datagovsg_metadata` snapshots.

## 10. Viewing the site locally

```
python -m pipeline build-site --no-smoke     # writes web/data/
python -m http.server 8000 --directory web
```

Open <http://localhost:8000/>. The street map at zoom ("Show street map") needs a network
connection (OneMap tiles); everything else works offline. To see every field the page receives, use
`dev/preview_map.html` (see `dev/README.md`).

## 11. Updating the public repository

The public repository is a single-commit export of this one's `main`, never a push of its
history (which holds OneMap-derived values from before the OSM pivot).

1. On `main`, with every check passing: `pytest`, `run` for each release, `build-site
   --publish` (smoke test included).
2. Refresh the write-up's appendix: `python dev/writeup_numbers.py` and the A7 to A10
   commands; update the figures and the date.
3. Export to an empty folder outside the repository, then audit it from the repository root:

   ```
   git archive --format=tar main | tar -x -C ../export
   python dev/public_audit.py ../export     # must end "AUDIT PASSED: zero hits"
   ```

   A hit is never allow-listed: remove the value from `main` and export again.
4. In the export: `git init`, one commit authored and committed under the GitHub noreply
   address, and push it to the public repository only with the user's approval.
5. Check a fresh clone: create the env, `pytest`, `build-site --publish --no-live-tiles`.
6. GitHub Actions (`.github/workflows/pages.yml`) then tests, builds `web/data/` and deploys
   `web/` to GitHub Pages. `--publish` fails the deploy while any wording row is unapproved.
   The `live-smoke` job then waits for the deployed site to serve that build and runs the
   smoke test against it with OneMap blocked; if it fails, the live site has a problem the
   local checks missed. A re-run replays the original event; to deploy by hand, use "Run
   workflow" (`gh workflow run pages.yml`).
