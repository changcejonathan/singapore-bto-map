# Data notice

The code in this repository is under the MIT licence (`LICENSE`). The data the pipeline
publishes (the generated `web/data/` JSON) and the processed tables tracked in `data/` come
from the sources below, each under its own terms. The same credits are shown on the page.

## OpenStreetMap: site outlines, site points and walking routes

Site outlines, the site points computed from them, the walking routes to MRT exits and the
walk distances and times are derived from OpenStreetMap data.

© OpenStreetMap contributors. Available under the Open Database Licence (ODbL) 1.0:
<https://www.openstreetmap.org/copyright>. Data derived from it in this repository (the
`site_outlines` and `walk_to_mrt` tables, the `lat`/`lon` and `osm_id` columns of
`data/curated/site_locations.csv`, and the outlines and routes in `web/data/`) is made
available under the same licence.

The raw Overpass snapshots (`data/raw/osm/`) are kept locally and not distributed.

## data.gov.sg: resale price levels, MRT exits, planning areas

Contains information from the following datasets, accessed from data.gov.sg and made
available under the terms of the Singapore Open Data Licence version 1.0
(<https://data.gov.sg/open-data-licence>):

| Dataset | Accessed | Used for |
|---|---|---|
| Resale flat prices based on registration date from Jan-2017 onwards | 27 October 2026 (June 2026 release); 7 November 2026 (February and November 2026 releases) | Resale price levels near each project |
| LTA MRT Station Exit (GEOJSON) | 27 October 2026 | The MRT exits the walks end at |
| Master Plan 2019 Planning Area Boundary (No Sea) | 27 October 2026 | The base map's planning areas (URA) |

Access dates are each snapshot's `retrieved_at` in `data/manifest.csv`.

The repository includes files derived from these datasets in `data/processed/site_inputs/`:
the MRT station exits, the planning areas simplified to 4 decimal places, and the dataset
names (from data.gov.sg's metadata for each dataset). The raw downloads in
`data/raw/datagovsg/` are kept locally and not distributed.

## HDB: launch, policy and application-rate facts

Project rosters, flat supply and prices, HDB's printed resale comparables, subsidy recovery
rates, income ceilings, financing rules, classification rules, grant tiers, allocation
quotas and application rates are facts extracted from documents published by the Housing &
Development Board (HDB): press releases and their annexes, sales brochures, site plans, rate
pages and policy pages. They are attributed to HDB, with each value's source document and
page recorded in its `source_ref`.

HDB's documents themselves are not included in this repository or published with the site.
This project is independent and is not endorsed by HDB.

## OneMap: street map tiles

Once a project is selected, or at close zoom, the page offers a "Show street map" button. Only when a visitor presses it does
the page load street map tiles live from OneMap (Singapore Land Authority), shown with
OneMap's logo and attribution; until then nothing contacts OneMap. The choice lasts only while
the page is open; the page stores nothing. No OneMap data is stored or published.

## Third-party code

D3 7.9.0 is bundled in `web/vendor/` under the ISC licence (`web/vendor/d3-LICENSE.txt`).

The Barlow and Barlow Semi Condensed typefaces (Jeremy Tribby) are bundled in
`web/vendor/fonts/` (Latin subset, WOFF2, from Google Fonts) under the SIL Open Font
License 1.1 (`web/vendor/fonts/OFL-Barlow.txt`, `OFL-BarlowSemiCondensed.txt`). The page
loads them from the site itself; it makes no request to a font service.
