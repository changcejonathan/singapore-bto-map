# Dev tools

Local review aids. Not part of the site, the pipeline or the tests, and never published.

## writeup_numbers.py

Recomputes the figures in `docs/writeup.md`, one section per appendix reference (A1, A2, ...).
Read-only: it reads tracked files and git history and writes nothing. A15 also reads two
local raw resale snapshots and is skipped without them.

```
python dev/writeup_numbers.py
```

## resale_gaps.py

Recomputes the figures behind the written explanations of the February and November resale
gaps (`docs/LEARNINGS.md`, "Resale medians against HDB's printed comparables, 2026-02 and
2026-11"). For each of the five pairs it recomputes the level, then breaks its sales down by
floor area, remaining lease and street, with each street's distance from the site point to
its nearest mapped point in the release's pinned OSM snapshots. Read-only: it reads only the
snapshots each frozen release pins in `inputs.csv` (local raw files, checked by sha256) and
writes nothing. It stops if a pinned file is missing.

```
python dev/resale_gaps.py
```

## public_audit.py

Audits a public export before anything leaves the private repository (runbook section 11):
OneMap coordinates and figures (from the local OneMap cache and the archived PoC), secrets,
local paths, email addresses, and files that mustn't be exported. Run it from the private
repository on the extracted `git archive`; it exits 0 only with zero hits and never prints a
secret's value. The rules and their limits are in the script's docstring.

```
git archive --format=tar main | tar -x -C ../export
python dev/public_audit.py ../export
```

## preview_map.html

A plain Leaflet map of whatever `build-site` last wrote to `web/data/`: one radio button per
release, each project's site outline and point, and on click every field of that project's
JSON as `path = value`, with blank values shown in red. Use it to check what the page
receives, without the front end's formatting in the way.

```
python -m pipeline build-site --no-smoke    # if web/data/ is missing or stale
python -m http.server 8000                  # from the repo root
```

Then open <http://localhost:8000/dev/preview_map.html>. It loads Leaflet 1.9.4 from unpkg and
OneMap's Grey tiles live, so it needs a network connection.
