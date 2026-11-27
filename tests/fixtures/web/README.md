# Web test fixtures (block 6)

`preview_root/` is a dummy release in preview (`9999-01`), because no real preview has been
captured yet. Every value is made up and labelled "dummy"; none of it is ever written to
`web/data/`. The smoke test (`pipeline/smoke_test.py`) builds its JSON with
`build_site.preview_json`, using the real catalogue, and serves it to the page by intercepting
the requests for `data/releases.json` and `data/9999-01.json`. Row 2 has no project name and no
location note, to exercise the blank-value display.
