"""Browser smoke test of web/ (block 6; ported from poc_pipeline/smoke_test.py and extended).

Serves web/ over HTTP and drives the installed Chrome headlessly with Playwright. Checks:
  1. Every release in data/releases.json: no console errors; one marker, one outline and one list
     entry per project; a panel opens for every project, names it, and shows no empty-looking
     value ("null", "undefined", "NaN", an empty cell); each resale card with a stated reason
     shows the reason and not "Too few recent sales" (panel gap G2), and each with tier
     reference or none and k >= 1 shows the comparable-sales sentence (G1); each rates line
     reads the state's label (Final when closed) and the release's one as-at date (G3).
  2. The toggle: switching releases leaves the map's extent unchanged.
  3. A #<project_id> hash opens that project's panel in its release.
  4. Keyboard: arrow keys move through the list, Enter opens a panel with focus in it, Escape
     closes it and returns focus to the list entry.
  5. The flat-type filter hides list entries that don't offer the type.
  6. The dummy preview (tests/fixtures/web/preview_root, never in web/data): listed, no markers,
     every entry badged preliminary, panel opens.
  6b. The dummy launched release (the newest launched or closed release's data under ID
     9998-01, its rates marked provisional; never in web/data): every panel opens and its rates
     line reads Provisional with the one as-at date.
  7. Live OneMap tiles, click-to-load: no OneMap request on the island view, nor once zoomed
     into a project before "Show street map" is pressed (the button and the privacy line shown,
     the attribution not); the button shows as soon as a project is selected from the list,
     before the zoom, filled and with a map icon, on the map; after pressing it tiles load; no tile request carries a cookie,
     Authorization header or token; OneMap's attribution (inserted on the first tile load) and
     the privacy line are shown, the "unavailable" line isn't; the retry cap never trips; "Hide
     street map" removes the tiles and the attribution, and no tile request starts after it. A
     cookie OneMap sets without SameSite=Strict is a WARNING.
  8. Tile host blocked (after pressing "Show street map"): no console errors besides the failed
     OneMap requests; outline, route and exits drawn; panel open; no failed tile left visible;
     the "unavailable" line shown and the attribution and button not; the cap trips on the third
     consecutive failure and no tile request starts after it.
  9. 390 px (a true mobile viewport, PoC LEARNINGS): no horizontal scroll on the island view or
     with a panel open; the panel and its close button fit the screen; closing the panel keeps
     the map zoomed into the project with its route, the street-map button is in view on the
     map (not under anything) and the privacy line sits below the map; "Whole island" clears
     the route and hides the button.

Check 7's live part needs network access to OneMap. Run alone (python -m pipeline smoke) its
failures fail the test; inside build-site they're warnings, so a OneMap outage can't block a
data build (user, 2026-11-07). With --no-live-tiles (CI, user 2026-11-27) every page blocks
OneMap's host and the live part is skipped, so the test never contacts OneMap.

With --base-url (the post-deploy check in CI, user 2026-11-29) the checks run against the
deployed site instead of a local server, after wait_for_deploy has found every file of the local
web/ build served there byte for byte. CI runs it with --no-live-tiles too.
"""
import functools
import http.server
import json
import re
import threading
from pathlib import Path
from urllib.parse import urlparse

TILE_HOST = "www.onemap.gov.sg"
PREVIEW_ROOT = Path("tests") / "fixtures" / "web" / "preview_root"
PREVIEW_RELEASE = "9999-01"
EMPTY = re.compile(r"\b(null|undefined|NaN)\b")

# Records, in page order, each tile request start (an <image> href being set), each tile load
# or error, and the moment the "street map unavailable" line appears (the cap tripping).
TILE_LOG = """
window.__tileLog = [];
const inTiles = t => t instanceof Element && t.closest('.tiles');
document.addEventListener('load', e => inTiles(e.target) && __tileLog.push('load'), true);
document.addEventListener('error', e => inTiles(e.target) && __tileLog.push('error'), true);
new MutationObserver(ms => { for (const m of ms) {
  if (m.target.nodeName === 'image' && m.attributeName === 'href' && m.oldValue !== m.target.getAttribute('href'))
    __tileLog.push('start');
  if (m.target.id === 'tiles-off' && !m.target.hidden) __tileLog.push('off');
} }).observe(document, { subtree: true, attributes: true, attributeOldValue: true,
  attributeFilter: ['href', 'hidden'] });
"""


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(web):
    handler = functools.partial(QuietHandler, directory=str(web))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def is_onemap(url):
    return urlparse(url).hostname == TILE_HOST


def deployed_files(web):
    """Every file the deployed site should serve: web/ as build-site leaves it."""
    return sorted(p.relative_to(web).as_posix() for p in web.rglob("*") if p.is_file())


def wait_for_deploy(root, base_url, timeout=600, interval=20, say=print, fetch=None):
    """Polls the deployed site until every file in the local web/ build is served there byte for
    byte (GitHub Pages' CDN can serve the previous deploy for up to max-age=600 s), so the
    smoke test then checks this build. Returns False, naming the files that differ, on timeout."""
    import time
    import urllib.request

    def get(url):
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "singapore-bto-map smoke test"}),
                                    timeout=30) as r:
            return r.read()
    fetch = fetch or get
    web = root / "web"
    names = deployed_files(web)
    base = base_url.rstrip("/")
    deadline = time.monotonic() + timeout
    while True:
        differ = []
        for name in names:
            try:
                same = fetch(f"{base}/{name}") == (web / name).read_bytes()
            except OSError:
                same = False
            if not same:
                differ.append(name)
        if not differ:
            say(f"  deploy matches the local build: {len(names)} files at {base}")
            return True
        if time.monotonic() >= deadline:
            say(f"  FAIL  deploy still differs from the local build after {timeout} s: {', '.join(differ[:10])}")
            return False
        say(f"  waiting for the deploy: {len(differ)} of {len(names)} files differ")
        time.sleep(interval)


@functools.cache
def _wording(web):
    return json.loads((web / "data" / "wording.json").read_text(encoding="utf-8"))


def say_wording(web, fact_id):
    """The page's wording for a ui_text row, as build-site wrote it to data/wording.json."""
    return _wording(web)[fact_id]["wording"]


def say_label(web, fact_id):
    return _wording(web)[fact_id]["label"]


def _fill(text, **values):
    return re.sub(r"\{([a-z_][a-z0-9_]*)\}", lambda m: str(values[m.group(1)]), text)


def _money(v):
    return f"${v:,}"


def day_name(ymd):
    """The page's dayName: '11 Nov 2026'."""
    from datetime import date
    d = date.fromisoformat(ymd[:10])
    return f"{d.day} {d.strftime('%b %Y')}"


def resale_expectations(web, row):
    """(text the resale card must show, text it must not) for one resale_levels row: a stated
    reason alone (panel gap G2), or the comparable-sales sentence where k >= 1 (G1)."""
    too_few = say_wording(web, "resale_too_few").split("{")[0]
    if row.get("blank_reason"):
        return [row["blank_reason"]], [too_few]
    k = row.get("comparable_k")
    if row.get("tier") in ("reference", "none") and isinstance(k, int) and k >= 1:
        w = say_wording(web, "resale_comparable_sales")
        if k == 1:
            return [_fill(w["one"], min=_money(row["comparable_min"]))], []
        return [_fill(w["many"], k=f"{k:,}", min=_money(row["comparable_min"]),
                      max=_money(row["comparable_max"]))], []
    return [], []


def rates_line(web, doc, state):
    """The rates line the panel must show: the state's badge and the one as-at date (G3)."""
    dates = sorted({r["as_at"] for r in doc.get("application_rates") or []})
    badge = say_label(web, "rates_final_label" if state == "closed" else "rates_provisional_label")
    if len(dates) != 1:
        return None
    return f"{badge} {say_label(web, 'application_rate_as_at')}: {day_name(dates[0])}"


DUMMY_LAUNCHED = "9998-01"


def launched_fixture(doc, launch_date):
    """A dummy launched release for the smoke test only (never written to web/data): a closed
    release's site data under another release ID, its rates marked provisional, so the panel's
    Provisional label is exercised before a real launched release exists. It keeps the source
    release's launch date, which the panel's "Applications opened" line shows."""
    release = doc["release"]
    d = json.loads(json.dumps(doc).replace(f'"{release}_', f'"{DUMMY_LAUNCHED}_'))
    d["release"] = DUMMY_LAUNCHED
    d["releases"] = {**d["releases"], "release": DUMMY_LAUNCHED, "rates_status": "provisional"}
    d["application_rates"] = [{**r, "final": False} for r in d.get("application_rates") or []]
    entry = {"release": DUMMY_LAUNCHED, "label": "Dummy launched release (test fixture)",
             "state": "launched", "launch_date": launch_date}
    return d, entry


def preview_fixture(root):
    from pipeline import build_site, catalogue
    doc = build_site.preview_json(root / PREVIEW_ROOT, PREVIEW_RELEASE, catalogue.load(root))
    entry = {"release": PREVIEW_RELEASE, "label": "Dummy preview (test fixture)",
             "state": "preview", "launch_date": ""}
    return doc, entry


def run(root, say=print, live_tiles_fail=True, live_tiles=True, base_url=None):
    """live_tiles=False (--no-live-tiles, CI): every page blocks OneMap's host, so nothing
    reaches OneMap, and check 7's live-tile part is skipped. base_url (--base-url): test the
    deployed site there instead of serving web/; the expected values still come from the local
    web/data/, which wait_for_deploy has checked equals the deployed copy."""
    from playwright.sync_api import sync_playwright

    web = root / "web"
    meta = json.loads((web / "data" / "releases.json").read_text(encoding="utf-8"))
    docs = {r["release"]: json.loads((web / "data" / f"{r['release']}.json").read_text(encoding="utf-8"))
            for r in meta["releases"]}
    launched = [r["release"] for r in meta["releases"] if r["state"] != "preview"]
    preview_doc, preview_entry = preview_fixture(root)
    states = {r["release"]: r["state"] for r in meta["releases"]}
    launch_dates = {r["release"]: r.get("launch_date") or "" for r in meta["releases"]}
    dummy_doc, dummy_entry = (launched_fixture(docs[launched[0]], launch_dates[launched[0]])
                              if launched else (None, None))
    failures, warnings = [], []

    def check(ok, what, live=False):
        if ok:
            say("  PASS  " + what)
        elif live and not live_tiles_fail:
            say("  WARN  " + what)
            warnings.append(what)
        else:
            say("  FAIL  " + what)
            failures.append(what)

    def warn(ok, what):
        say(("  PASS  " if ok else "  WARN  ") + what)

    if base_url:
        server, base = None, base_url.rstrip("/")
        say(f"  testing the deployed site at {base}")
    else:
        server, base = serve(web)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)

        def open_page(url, block_tiles=False, with_preview=False, mobile=False, with_launched=False):
            if mobile:
                context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True,
                                              has_touch=True, device_scale_factor=2)
            else:
                context = browser.new_context(viewport={"width": 1280, "height": 900})
            if block_tiles or not live_tiles:
                context.route(f"https://{TILE_HOST}/**", lambda route: route.abort())
            if with_preview:
                body = json.dumps({**meta, "releases": [preview_entry] + meta["releases"]})
                context.route("**/data/releases.json", lambda route: route.fulfill(
                    status=200, content_type="application/json", body=body))
                context.route(f"**/data/{PREVIEW_RELEASE}.json", lambda route: route.fulfill(
                    status=200, content_type="application/json", body=json.dumps(preview_doc)))
            if with_launched:
                body = json.dumps({**meta, "releases": meta["releases"] + [dummy_entry]})
                context.route("**/data/releases.json", lambda route: route.fulfill(
                    status=200, content_type="application/json", body=body))
                context.route(f"**/data/{DUMMY_LAUNCHED}.json", lambda route: route.fulfill(
                    status=200, content_type="application/json", body=json.dumps(dummy_doc)))
            context.add_init_script(TILE_LOG)
            page = context.new_page()
            errors, onemap = [], []
            page.on("console", lambda m: m.type == "error" and not m.location.get("url", "").endswith("/favicon.ico")
                    and errors.append((m.text, m.location.get("url", ""))))
            page.on("pageerror", lambda e: errors.append((str(e), "")))
            page.on("request", lambda r: is_onemap(r.url) and onemap.append(r))
            page.goto(url)
            page.wait_for_selector("#project-list li", state="attached")
            return page, errors, onemap

        def choose(page, release):
            page.locator(f"input[name=exercise][value='{release}']").check()
            page.wait_for_function(
                "n => document.querySelectorAll('#project-list li').length === n",
                arg=len(docs[release]["projects"]) if release in docs
                else len(dummy_doc["projects"]) if release == DUMMY_LAUNCHED
                else len(preview_doc["preview"]))

        def norm(s):
            return " ".join((s or "").split())

        def resale_bad(page, p):
            """Resale pairs, one per flat type's block: a stated reason alone (G2); the
            comparable-sales sentence where k >= 1 (G1)."""
            pairs = page.locator("#panel-body .resale-pair")
            rows = p.get("resale_levels") or []
            if pairs.count() != len(rows):
                return [f"{p['project_id']}: {pairs.count()} resale pairs for {len(rows)} rows"], 0
            bad, checked = [], 0
            for r in rows:
                want, never = resale_expectations(web, r)
                if not want and not never:
                    continue
                checked += 1
                pair = page.locator(f"#panel-body .resale-pair[data-flat='{r['flat_type']}']")
                if pair.count() != 1:
                    bad.append(f"{p['project_id']} {r['flat_type']}: {pair.count()} resale pairs")
                    continue
                text = norm(pair.text_content())
                bad += [f"{p['project_id']} {r['flat_type']}: no {w!r}" for w in want if norm(w) not in text]
                bad += [f"{p['project_id']} {r['flat_type']}: shows {w!r}" for w in never if norm(w) in text]
            return bad, checked

        def rates_bad(page, doc, p, state):
            """The rates line: the state's label and the one as-at date (G3). Each flat type's
            block with rates carries it (flat type first, 2026-12-03), so every copy must read
            the same, one per type a rate pool covers."""
            got = [norm(t) for t in page.locator(
                "#panel-body p:has(.badge.final), #panel-body p:has(.badge.provisional)").all_text_contents()]
            pools = [r for r in doc.get("rate_pools") or [] if p["project_id"] in r["project_ids"]]
            types = {f["flat_type"] for f in p["flat_types"]} | {r["flat_type"] for r in p.get("resale_levels") or []}
            covered = {t for r in pools for t in r["flat_types"]} & types
            want = [rates_line(web, doc, state)] * len(covered)
            return [] if got == want else [f"{p['project_id']}: {got} (expected {want})"]

        def panel_ok(page, name):
            page.wait_for_selector("#panel:not([hidden])")
            text = page.locator("#panel-body").inner_text()
            empty_cells = page.locator("#panel-body dd:empty, #panel-body td:empty, #panel-body th:empty").count()
            policy_ids = re.search(r"[A-Z_]+_\d{4}-\d{2}", text)   # kept in the data, never shown
            return name in text and not EMPTY.search(text) and empty_cells == 0 and not policy_ids, text

        # 1-2. Every release: markers, outlines, list, every panel; the toggle keeps the extent.
        page, errors, onemap = open_page(f"{base}/index.html")
        check(not onemap, f"island view: no OneMap request before zooming ({len(onemap)})")
        extent = page.locator("path.area").first.get_attribute("d")
        default = page.locator("input[name=exercise]:checked").get_attribute("value")
        check(default == launched[0], f"opens on the newest launched release ({default})")
        osm_url = next((l["url"] for l in meta["site_links"] if l["link_id"] == "osm_copyright"), None)
        osm_link = page.locator("[data-w=page_attribution] a")
        check(osm_url and osm_link.count() == 1 and osm_link.get_attribute("href") == osm_url
              and osm_link.text_content() == "© OpenStreetMap contributors",
              "attribution links \"© OpenStreetMap contributors\" to OSM's copyright page")
        for release in launched:
            choose(page, release)
            projects = docs[release]["projects"]
            n = len(projects)
            check(page.locator("circle.marker").count() == n, f"{release}: {page.locator('circle.marker').count()} markers for {n} projects")
            check(page.locator("path.outline").count() == n, f"{release}: {page.locator('path.outline').count()} outlines")
            check(page.locator("#project-list li").count() == n, f"{release}: {page.locator('#project-list li').count()} list entries")
            check(page.locator("path.area").first.get_attribute("d") == extent, f"{release}: map extent unchanged by the toggle")
            credits = page.locator("#credits p")
            want_credits = len(docs[release]["dataset_credits"])
            check(want_credits > 0 and credits.count() == want_credits
                  and all("Singapore Open Data Licence" in t for t in credits.all_inner_texts()),
                  f"{release}: {credits.count()} data.gov.sg credits for {want_credits} datasets")
            # A wrongly wound outline fills the whole map (d3 reads it as globe minus site).
            big = page.evaluate("""() => [...document.querySelectorAll('path.outline')]
                .filter(p => { const b = p.getBBox(); return b.width > 60 || b.height > 60; }).length""")
            check(big == 0, f"{release}: every outline drawn at site size ({big} too large)")
            resale_problems, resale_checked, rate_problems = [], 0, []
            for p in projects:
                pid, name = p["project_id"], p["projects"]["project_name"]
                page.locator(f"#project-list button[data-id='{pid}']").click()
                ok, text = panel_ok(page, name)
                bad = EMPTY.findall(text)
                check(ok, f"{release}: panel for {name}{' ' + str(bad) if bad else ''}")
                b, n_checked = resale_bad(page, p)
                resale_problems += b
                resale_checked += n_checked
                rate_problems += rates_bad(page, docs[release], p, states[release])
                walk = page.locator("text.walk-label")
                minutes = p["walk_to_mrt"]["walk_minutes"]
                check(walk.count() == 1 and f" {minutes} min" in f" {walk.text_content()}",
                      f"{release}: walk time on the map for {name} ({walk.text_content() if walk.count() else 'none'})")
                page.keyboard.press("Escape")
                page.wait_for_selector("#panel[hidden]", state="attached")
            check(not resale_problems, f"{release}: resale cards show a stated reason alone and the "
                                       f"comparable sales where k >= 1 ({resale_checked} rows) {resale_problems or ''}")
            line = rates_line(web, docs[release], states[release])
            check(not rate_problems and (line is not None or states[release] == "launched"),
                  f"{release}: every panel's rates line reads \"{line}\" {rate_problems or ''}")
        check(not errors, f"releases: no console errors {errors or ''}")

        # 3. Hash opens a project in a non-default release.
        other = launched[-1]
        target = docs[other]["projects"][0]
        page.goto(f"{base}/index.html#{target['project_id']}")
        page.reload()
        page.wait_for_selector("#panel:not([hidden])")
        checked = page.locator("input[name=exercise]:checked").get_attribute("value")
        check(checked == other and target["projects"]["project_name"] in page.locator("#panel-body").inner_text(),
              f"hash #{target['project_id']} opens its panel in {other}")
        page.keyboard.press("Escape")

        # 4. Keyboard.
        choose(page, launched[0])
        first = page.locator("#project-list button").first
        first.focus()
        page.keyboard.press("ArrowDown")
        second_id = page.evaluate("document.activeElement.dataset.id")
        page.keyboard.press("Enter")
        page.wait_for_selector("#panel:not([hidden])")
        in_panel = page.evaluate("document.getElementById('panel').contains(document.activeElement)")
        page.keyboard.press("Escape")
        back = page.evaluate("document.activeElement.dataset.id")
        check(second_id and in_panel and back == second_id,
              f"keyboard: arrow, Enter opens the panel with focus in it, Escape returns to {second_id}")
        page.keyboard.press("Tab")
        check(page.evaluate("document.activeElement !== document.body"), "keyboard: Tab moves focus on from the list")

        # 4b. Desktop: scrolling the details scrolls only them; the map stays in view (user,
        # 2026-11-08).
        page.locator("#project-list button").first.click()
        page.wait_for_selector("#panel:not([hidden])")
        page.wait_for_timeout(1000)
        side = page.locator("#side").bounding_box()
        page.mouse.move(side["x"] + side["width"] / 2, side["y"] + side["height"] / 2)
        for _ in range(15):
            page.mouse.wheel(0, 800)
        page.wait_for_timeout(300)
        state = page.evaluate("""() => { const s = document.getElementById('side');
            const m = document.getElementById('map').getBoundingClientRect();
            const c = document.getElementById('close').getBoundingClientRect();
            return { pageY: scrollY, sideTop: s.scrollTop, scrollable: s.scrollHeight > s.clientHeight,
                     mapTop: m.top, mapBottom: m.bottom, closeTop: c.top, sTop: s.getBoundingClientRect().top,
                     h: innerHeight }; }""")
        check(state["scrollable"] and state["sideTop"] > 0 and state["pageY"] == 0
              and state["mapTop"] >= 0 and state["mapBottom"] <= state["h"]
              and state["sTop"] - 1 <= state["closeTop"] < state["sTop"] + 60,
              f"desktop: wheel over the details scrolls only them (details {state['sideTop']:.0f} px, "
              f"page {state['pageY']}, map {state['mapTop']:.0f}-{state['mapBottom']:.0f} of {state['h']}, "
              f"close button at the top)")
        page.keyboard.press("Escape")
        page.wait_for_selector("#panel[hidden]", state="attached")

        # 4c. Previous / Next in list order, Back returns to the previous project, the exercise
        # sheet holds the policy tables, and the exercise table lists every Annex A row
        # (redesign 2026-12-03).
        projects = docs[launched[0]]["projects"]
        ids = [p["project_id"] for p in projects]
        page.locator(f"#project-list button[data-id='{ids[0]}']").click()
        page.wait_for_selector("#panel:not([hidden])")
        first_prev_off = page.locator("#prev").is_disabled()
        page.locator("#next").click()
        page.wait_for_function("id => location.hash === '#' + id", arg=ids[1])
        moved = projects[1]["projects"]["project_name"] in page.locator("#panel-body").inner_text()
        page.go_back()
        page.wait_for_function("id => location.hash === '#' + id", arg=ids[0])
        back = projects[0]["projects"]["project_name"] in page.locator("#panel-body").inner_text()
        check(first_prev_off and moved and back,
              "previous / next: first project has no previous, Next opens the second, Back returns")
        page.locator("#panel-body [data-open-sheet]").click()
        page.wait_for_selector("#sheet:not([hidden])")
        sheet_tables = page.locator("#sheet-body table").count()
        page.keyboard.press("Escape")
        page.wait_for_selector("#sheet[hidden]", state="attached")
        check(sheet_tables > 0 and page.locator("#panel").is_visible(),
              f"exercise sheet: {sheet_tables} policy tables; Escape returns to the project")
        page.keyboard.press("Escape")
        page.wait_for_selector("#panel[hidden]", state="attached")
        page.locator("#view-switch button[data-view='table']").click()
        want_rows = sum(len(p["flat_types"]) for p in projects)
        got_rows = page.locator("#table-view tbody tr[data-flat]").count()
        empty = page.locator("#table-view td:empty, #table-view th:empty").count()
        page.locator(f"#table-view .table-project[data-id='{ids[-1]}']").click()
        page.wait_for_selector("#panel:not([hidden])")
        opened = projects[-1]["projects"]["project_name"] in page.locator("#panel-body").inner_text()
        page.keyboard.press("Escape")
        page.wait_for_selector("#panel[hidden]", state="attached")
        page.locator("#view-switch button[data-view='list']").click()
        check(got_rows == want_rows and empty == 0 and opened,
              f"exercise table: {got_rows} rows for {want_rows} Annex A rows, no empty cells, a project opens from it")

        # 5. Filter.
        # The least-offered flat type, so the filter has something to hide.
        projects = docs[launched[0]]["projects"]
        offers = {}
        for p in projects:
            for t in {f["flat_type"] for f in p["flat_types"]}:
                offers[t] = offers.get(t, 0) + 1
        ftype, want = min(offers.items(), key=lambda kv: (kv[1], kv[0]))
        page.select_option("#flat-filter", ftype)
        shown = page.locator("#project-list li:not([hidden])").count()
        dimmed = page.locator("g.mark.dim").count()
        check(shown == want and dimmed == len(projects) - want,
              f"filter {ftype}: {shown} list entries and {len(projects) - dimmed} markers for "
              f"{want} projects offering it")
        page.select_option("#flat-filter", "")
        page.context.close()

        # 6. Dummy preview.
        page, errors, _ = open_page(f"{base}/index.html", with_preview=True)
        default = page.locator("input[name=exercise]:checked").get_attribute("value")
        check(default == launched[0], f"preview present: still opens on the newest launched ({default})")
        choose(page, PREVIEW_RELEASE)
        n = len(preview_doc["preview"])
        check(page.locator("#project-list li").count() == n and page.locator("circle.marker").count() == 0,
              f"preview: {n} list entries, no markers")
        badges = page.locator("#project-list li .badge.preliminary").count()
        check(badges == n, f"preview: {badges} of {n} entries badged preliminary")
        for i in range(n):
            page.locator("#project-list button").nth(i).click()
            page.wait_for_selector("#panel:not([hidden])")
            text = page.locator("#panel-body").inner_text()
            check(page.locator("#panel-body .badge.preliminary").count() == 1 and not EMPTY.search(text)
                  and page.locator("#panel-body dd:empty").count() == 0,
                  f"preview: panel {i + 1} badged preliminary, no empty values")
            page.keyboard.press("Escape")
        check(not errors, f"preview: no console errors {errors or ''}")
        page.context.close()

        # 6b. Dummy launched release (a closed release's data, rates provisional; never in
        # web/data): every panel's rates line reads Provisional with the one as-at date (G3).
        if dummy_doc is not None:
            page, errors, _ = open_page(f"{base}/index.html", with_launched=True)
            choose(page, DUMMY_LAUNCHED)
            problems = []
            for p in dummy_doc["projects"]:
                page.locator(f"#project-list button[data-id='{p['project_id']}']").click()
                ok, text = panel_ok(page, p["projects"]["project_name"])
                if not ok:
                    problems.append(f"{p['project_id']}: panel")
                problems += rates_bad(page, dummy_doc, p, "launched")
                page.keyboard.press("Escape")
                page.wait_for_selector("#panel[hidden]", state="attached")
            check(not problems, f"dummy launched: every panel's rates line reads "
                                f"\"{rates_line(web, dummy_doc, 'launched')}\" {problems or ''}")
            check(not errors, f"dummy launched: no console errors {errors or ''}")
            page.context.close()

        def show_street_map(page):
            page.wait_for_selector("#street-map:not([hidden])")
            page.locator("#street-map-btn").click()

        # 7. Click-to-load, then live tiles (skipped with --no-live-tiles). The button shows as
        # soon as a project is selected from the list, before the zoom has run (user, 2026-11-29).
        sel = docs[launched[0]]["projects"][0]
        page, errors, onemap = open_page(f"{base}/index.html", block_tiles=not live_tiles)
        page.locator(f"#project-list button[data-id='{sel['project_id']}']").click()
        check(page.locator("#street-map").is_visible(),
              "street map: button shown as soon as a project is selected, before the zoom")
        page.wait_for_timeout(1500)
        btn = page.locator("#street-map-btn")
        sm, mp = page.locator("#street-map").bounding_box(), page.locator("#map").bounding_box()
        check(sm["x"] >= mp["x"] and sm["x"] + sm["width"] <= mp["x"] + mp["width"] and sm["y"] >= mp["y"]
              and btn.locator("svg.icon").count() == 1 and btn.evaluate(
                  "b => getComputedStyle(b).backgroundColor !== getComputedStyle(document.body).backgroundColor"),
              f"street map: filled button with a map icon, on the map ({sm['width']:.0f} x {sm['height']:.0f} px)")
        check(not onemap, f"street map: no OneMap request when zoomed in before the button is pressed ({len(onemap)})")
        check(btn.is_visible() and btn.text_content() == say_wording(web, "tiles_show")
              and btn.get_attribute("aria-pressed") == "false",
              f"street map: \"{btn.text_content()}\" button shown, not pressed")
        check(page.locator("#street-map-note").is_visible() and page.locator("#street-map-note-below").is_hidden()
              and page.locator("#om-credit").is_hidden(),
              "street map: privacy line beside the button (not below the map); OneMap attribution hidden")
        if not live_tiles:
            say("  SKIP  live tiles: OneMap blocked (--no-live-tiles); check 8 covers the page without them")
        else:
            btn.click()
            page.wait_for_timeout(1500)
            page.wait_for_load_state("networkidle")
            check(btn.text_content() == say_wording(web, "tiles_hide") and btn.get_attribute("aria-pressed") == "true"
                  and page.locator("#street-map-note").is_hidden(),
                  f"street map: button now \"{btn.text_content()}\", pressed")
            tiles = [r for r in onemap if "/maps/tiles/" in r.url]
            loaded = [r for r in tiles if (resp := r.response()) and resp.status == 200]
            check(len(tiles) > 0 and len(loaded) == len(tiles),
                  f"live tiles: {len(loaded)} of {len(tiles)} tile requests returned 200", live=True)
            leaks = [r.url for r in onemap if (h := {k.lower(): v for k, v in r.all_headers().items()})
                     and ("cookie" in h or "authorization" in h or "token" in r.url.lower())]
            check(not leaks, f"live tiles: {len(onemap)} OneMap requests, none with cookie, Authorization or token {leaks or ''}")
            loose = sorted({c.split("=")[0] for r in onemap if (resp := r.response())
                            for c in (resp.header_values("set-cookie") or [])
                            if "samesite=strict" not in c.lower().replace(" ", "")})
            warn(not loose, f"live tiles: every cookie OneMap sets is SameSite=Strict {loose or ''}")
            check(page.locator("#om-attr").count() == 1 and page.locator("#om-attr").is_visible(),
                  "live tiles: OneMap attribution visible", live=True)
            check(page.locator("#om-privacy").is_visible(), "live tiles: privacy line visible", live=True)
            check(page.locator("#tiles-off").is_hidden(), "live tiles: 'unavailable' line hidden", live=True)
            check(not errors, f"live tiles: no console errors {errors or ''}", live=True)
            page.keyboard.press("Escape")
            page.wait_for_timeout(800)
            sel2 = docs[launched[0]]["projects"][1]
            page.locator(f"#project-list button[data-id='{sel2['project_id']}']").click()
            page.wait_for_timeout(1500)
            page.wait_for_load_state("networkidle")
            log = page.evaluate("__tileLog")
            check("off" not in log and page.locator("#tiles-off").is_hidden(),
                  f"live tiles: retry cap never tripped over two projects ({log.count('load')} loads, "
                  f"{log.count('error')} errors)", live=True)
            btn.click()
            before = len(page.evaluate("__tileLog"))
            page.mouse.move(400, 400)
            page.mouse.wheel(0, -300)
            page.wait_for_timeout(1000)
            started = page.evaluate("__tileLog")[before:].count("start")
            check(page.locator(".tiles image").count() == 0 and page.locator("#om-credit").is_hidden()
                  and btn.text_content() == say_wording(web, "tiles_show") and started == 0,
                  f"street map: \"Hide\" removes the tiles and attribution; {started} tile requests after it")
        page.context.close()

        # 8. Tiles blocked.
        page, errors, _ = open_page(f"{base}/index.html#{sel['project_id']}", block_tiles=True)
        show_street_map(page)
        page.wait_for_timeout(1500)
        other_errors = [e for e in errors if not is_onemap(e[1])]
        check(not other_errors, f"tiles blocked: no console errors besides failed OneMap requests "
                                f"({len(errors) - len(other_errors)} of those) {other_errors or ''}")
        check(page.locator("path.route").count() == 1 and page.locator("circle.mrt.chosen").count() == 1
              and page.locator("path.gap").count() == 2, "tiles blocked: route, both straight legs and chosen exit drawn")
        exits = page.locator("circle.mrt:not(.chosen)")
        check(exits.count() > 0 and exits.first.is_visible(), f"tiles blocked: {exits.count()} MRT exits shown")
        check(page.locator("#panel").is_visible() and sel["projects"]["project_name"] in page.locator("#panel-body").inner_text(),
              "tiles blocked: panel open for the project")
        n = page.locator(".tiles image:not([visibility=hidden])").count()
        check(n == 0, f"tiles blocked: {n} failed tiles left visible")
        check(page.locator("#tiles-off").is_visible(), "tiles blocked: 'unavailable' line visible")
        check(page.locator("#om-credit").is_hidden() and page.locator("#om-attr").count() == 0,
              "tiles blocked: OneMap attribution and privacy line hidden, logo never requested")
        check(page.locator("#street-map").is_hidden(), "tiles blocked: street-map button hidden once the cap trips")
        page.mouse.move(400, 400)
        page.mouse.wheel(0, -300)
        page.mouse.down(); page.mouse.move(300, 300); page.mouse.up()
        page.wait_for_timeout(1000)
        log = page.evaluate("__tileLog")
        trip = log.index("off") if "off" in log else None
        outcomes = [e for e in (log[:trip] if trip is not None else log) if e in ("load", "error")]
        check(trip is not None and outcomes[-3:] == ["error"] * 3 and outcomes.count("error") == 3,
              f"tiles blocked: cap tripped on the third consecutive failure ({outcomes.count('error')} failures before it)")
        after = log[trip + 1:].count("start") if trip is not None else -1
        check(after == 0, f"tiles blocked: {after} tile requests started after the cap tripped")
        page.context.close()

        # 9. 390 px.
        page, errors, _ = open_page(f"{base}/index.html", mobile=True)
        dims = page.evaluate("[innerWidth, document.documentElement.scrollWidth]")
        check(dims == [390, 390], f"390 px: island view innerWidth, scrollWidth = {dims}")
        page.locator("#project-list button").first.click()
        page.wait_for_selector("#panel:not([hidden])")
        page.wait_for_timeout(1000)
        dims = page.evaluate("[innerWidth, document.documentElement.scrollWidth]")
        box = page.locator("#panel").bounding_box()
        close = page.locator("#close").bounding_box()
        wide = page.evaluate("""() => [...document.querySelectorAll('#panel *')]
            .filter(e => e.getBoundingClientRect().right > innerWidth + 0.5).length""")
        check(dims == [390, 390] and box["x"] >= 0 and box["x"] + box["width"] <= 390 and wide == 0,
              f"390 px: panel fits ({box['width']:.0f} px wide, {wide} elements past the edge, {dims})")
        check(close["y"] >= 0 and close["x"] + close["width"] <= 390, "390 px: close button on screen")
        page.locator("#panel").evaluate("e => e.scrollTo(0, e.scrollHeight)")
        close = page.locator("#close").bounding_box()
        check(close["y"] >= 0 and close["y"] < 844, "390 px: close button stays on screen when scrolled")
        # The panel covers the map on a phone; closing it keeps the zoomed map, the route and the
        # street-map button in view (user, 2026-11-29).
        page.locator("#close").click()
        page.wait_for_timeout(800)
        sm, mp = page.locator("#street-map").bounding_box(), page.locator("#map").bounding_box()
        on_top = page.evaluate("""() => { const r = document.getElementById('street-map-btn').getBoundingClientRect();
            const e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
            return !!e && e.closest('#street-map-btn') !== null; }""")
        check(page.locator("#panel").is_hidden() and page.locator("#reset").is_visible()
              and page.locator("path.route").count() == 1,
              "390 px: closing the panel keeps the map zoomed into the project, route drawn")
        check(sm is not None and on_top and mp["y"] >= -1 and mp["y"] + mp["height"] <= 845   # 1 px: sub-pixel scroll
              and sm["x"] >= mp["x"] and sm["x"] + sm["width"] <= mp["x"] + mp["width"]
              and sm["y"] + sm["height"] <= mp["y"] + mp["height"],
              f"390 px: street-map button in view on the map ({sm['width']:.0f} x {sm['height']:.0f} px "
              f"in {mp['width']:.0f} x {mp['height']:.0f})" if sm else "390 px: street-map button in view on the map")
        below = page.locator("#street-map-note-below")
        nb = below.bounding_box() if below.is_visible() else None
        check(page.locator("#street-map-note").is_hidden() and nb is not None
              and nb["y"] >= mp["y"] + mp["height"] and nb["x"] >= 0 and nb["x"] + nb["width"] <= 390,
              "390 px: privacy line below the map, not on it")
        page.locator("#reset").click()
        page.wait_for_timeout(1000)
        check(page.locator("path.route").count() == 0 and page.locator("#street-map").is_hidden(),
              "390 px: \"Whole island\" clears the route and hides the street-map button")
        check(not errors, f"390 px: no console errors {errors or ''}")
        page.context.close()
        browser.close()
    if server:
        server.shutdown()

    say(f"  smoke test: {len(failures)} failed, {len(warnings)} warnings" if failures or warnings
        else "  smoke test: all checks passed")
    return 1 if failures else 0
