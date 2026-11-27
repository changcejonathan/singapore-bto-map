"""fetch: snapshot every source row with a URL into data/raw/ and record it in the manifest.

- Snapshots are named <name>_<YYYY-MM-DDTHHMM>.<ext> (Singapore time) and never overwritten.
- A source's snapshots are found through the manifest (source_name under the list's raw
  folder), never through file names, so files saved before this naming rule still count.
- repeat=no: skip the row if it already has a snapshot. repeat=yes: download, and keep the
  files only if the first file's sha256 differs from the latest snapshot with that extension
  (for js_page that is the HTML; the PDF render differs on every run).
- A closed release (last row of its status.csv) skips repeat=yes rows: "closed, not
  re-fetched" (user, 2026-11-07). --refetch still downloads.
- kind=manual rows are never downloaded. Any file named <name>_<YYYY-MM-DD[THHMM]>.<ext>
  in a row's folder that is not in the manifest is registered as a manual save. A manual row
  with nothing saved whose stage the release has passed (e.g. a closed release's preview) is
  reported as information. No manual row affects the exit code, which only failed downloads
  set.
"""
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import PurePosixPath
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from pipeline import manifest
from pipeline.config import load_settings, source_list
from pipeline.sources import (
    DATAGOVSG_ID,
    DATAGOVSG_METADATA_ID,
    columns_for,
    read_csv,
    validate_sources,
)

SGT = timezone(timedelta(hours=8))
SNAPSHOT = re.compile(r"(?P<name>[a-z][a-z0-9_]*)_(?P<date>\d{4}-\d{2}-\d{2})"
                      r"(?:T(?P<hh>\d{2})(?P<mm>\d{2}))?\.(?P<ext>[A-Za-z0-9]+)")
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36")
# Hosts sent the pipeline's own name instead (user, 2026-11-12): openstreetmap.org refuses a
# browser User-Agent from a script (HTTP 429), and its usage policy asks scripts to identify
# themselves. Same name as the Overpass client (pipeline/clients/osm.py).
OWN_NAME_HOSTS = {"www.openstreetmap.org"}
OWN_USER_AGENT = "bto_visualiser pipeline"
TIMEOUT = 60
DATAGOVSG_API = "https://api-open.data.gov.sg/v1/public/api/datasets/{}/{}"


class FetchError(Exception):
    pass


# ---------------------------------------------------------------- naming and decisions

def snapshot_filename(name, when, ext):
    return f"{name}_{when:%Y-%m-%dT%H%M}.{ext}"


def parse_snapshot_filename(filename):
    """(name, retrieved_at) for '<name>_<YYYY-MM-DD[THHMM]>.<ext>', else None."""
    m = SNAPSHOT.fullmatch(filename)
    if not m:
        return None
    try:
        date.fromisoformat(m["date"])
    except ValueError:
        return None
    if m["hh"] is None:
        return m["name"], m["date"]
    if int(m["hh"]) > 23 or int(m["mm"]) > 59:
        return None
    return m["name"], f"{m['date']}T{m['hh']}:{m['mm']}"


def rel(root, path):
    return path.relative_to(root).as_posix()


def snapshots_of(root, sl, rows, name):
    """Manifest rows that are snapshots of source `name` in this list."""
    prefix = rel(root, sl.raw_root) + "/"
    return [r for r in rows if r["source_name"] == name and r["path"].startswith(prefix)]


def latest_with_ext(snaps, ext):
    same = [r for r in snaps if PurePosixPath(r["path"]).suffix == f".{ext}"]
    return max(same, key=lambda r: r["retrieved_at"]) if same else None


def plan_row(row, snaps, closed=False):
    """What fetch does with a source row before any download: 'manual', 'no_url', 'skip'
    (repeat=no and a snapshot exists), 'closed' (repeat=yes in a closed release: not
    re-fetched; user, 2026-11-07) or 'download'."""
    if row["kind"] == "manual":
        return "manual"
    if not row["url"]:
        return "no_url"
    if row["repeat"] == "no" and snaps:
        return "skip"
    if row["repeat"] == "yes" and closed:
        return "closed"
    return "download"


def release_state(sl):
    """The release's current state from its status.csv, or None (no file, no rows, or not a
    release list)."""
    if sl.status_path is None or not sl.status_path.exists():
        return None
    rows = read_csv(sl.status_path)[1]
    return rows[-1]["state"] if rows else None


def passed_stages(settings, state):
    """Stages a release in `state` has gone past: settings.yaml states and stages run in
    step (preview -> preview, launched -> launch), so a launched release has passed the
    preview stage and a closed one the preview and launch stages."""
    if state not in settings["states"]:
        return set()
    return set(settings["stages"][:settings["states"].index(state)])


def is_unchanged(row, files, snaps):
    """True if a repeat=yes download matches the latest snapshot, so it isn't kept."""
    if row["repeat"] != "yes":
        return False
    ext, data = files[0]
    latest = latest_with_ext(snaps, ext)
    return latest is not None and latest["sha256"] == manifest.sha256_bytes(data)


# ---------------------------------------------------------------- manual saves

def find_manual_saves(root, sl, sources, rows, today):
    """(manifest rows to add, [(path, reason)] for files left unregistered)."""
    if not sl.raw_root.is_dir():
        return [], []
    listed = {r["path"] for r in rows}
    by_name = {s["name"]: s for s in sources}
    new, unregistered = [], []
    for path in sorted(p for p in sl.raw_root.rglob("*") if p.is_file()):
        relpath = rel(root, path)
        if relpath in listed:
            continue
        parsed = parse_snapshot_filename(path.name)
        if not parsed:
            unregistered.append((relpath, "name is not <name>_<YYYY-MM-DD[THHMM]>.<ext>"))
            continue
        name, retrieved_at = parsed
        source = by_name.get(name)
        if not source:
            unregistered.append((relpath, f"no source named {name!r}"))
            continue
        folder = sl.row_dir(source)
        if path.parent != folder:
            unregistered.append((relpath, f"{name!r} snapshots belong in {rel(root, folder)}/"))
            continue
        new.append({
            "path": relpath, "sha256": manifest.sha256_file(path),
            "bytes": path.stat().st_size, "release": sl.release, "source_name": name,
            "publisher": sl.row_publisher_name(source), "document": "",
            "source_url": source["url"],
            "retrieved_at": retrieved_at, "retrieved_at_basis": "manual",
            "notes": f"registered by fetch on {today}; date from file name",
        })
    return new, unregistered


# ---------------------------------------------------------------- downloaders
# Each takes a URL and returns ([(extension, bytes), ...], note); the first file is the one
# compared for repeat=yes, and note (usually "") goes into its manifest rows.

def http_session(url=""):
    s = requests.Session()
    own = urlparse(url).hostname in OWN_NAME_HOSTS
    s.headers["User-Agent"] = OWN_USER_AGENT if own else USER_AGENT
    retry = Retry(total=3, backoff_factor=5, status_forcelist=[429, 500, 502, 503, 504],
                  allowed_methods=["GET"], raise_on_status=False)
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    return s


def http_get(session, url, timeout=TIMEOUT):
    r = session.get(url, timeout=timeout)
    if r.status_code >= 400:
        raise FetchError(f"HTTP {r.status_code}")
    return r


def download_pdf(url):
    r = http_get(http_session(), url)
    if not r.content.startswith(b"%PDF"):
        raise FetchError(f"not a PDF (Content-Type {r.headers.get('Content-Type')!r})")
    return [("pdf", r.content)], ""


def download_html(url):
    r = http_get(http_session(url), url)
    content_type = r.headers.get("Content-Type", "")
    if "html" not in content_type:
        raise FetchError(f"not HTML (Content-Type {content_type!r})")
    return [("html", r.content)], ""


IDLE_WAIT_MS = 15_000
IDLE_NOTE = "network idle not reached after 15 s"


def download_js_page(url):
    """Render in headless Chromium: wait for load, then up to 15 s for network idle (some
    pages never go idle because of analytics beacons), and save anyway. Returns the DOM
    and a PDF print; the PDF is a visual record only.

    Returns (files, note), where note is IDLE_NOTE if network idle wasn't reached."""
    from playwright.sync_api import Error, TimeoutError, sync_playwright
    note = ""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                page = browser.new_page(user_agent=USER_AGENT)
                response = page.goto(url, wait_until="load", timeout=90_000)
                if response is None or response.status >= 400:
                    raise FetchError(f"HTTP {response.status if response else 'no response'}")
                try:
                    page.wait_for_load_state("networkidle", timeout=IDLE_WAIT_MS)
                except TimeoutError:
                    note = IDLE_NOTE
                html = page.content().encode("utf-8")
                pdf = page.pdf(format="A4", print_background=True)
            finally:
                browser.close()
    except Error as e:
        raise FetchError(f"Playwright: {str(e).splitlines()[0]}") from e
    return [("html", html), ("pdf", pdf)], note


def _datagovsg_json(response):
    try:
        body = response.json()
    except ValueError:
        raise FetchError(f"data.gov.sg API HTTP {response.status_code}, not JSON")
    if response.status_code not in (200, 201) or body.get("code") != 0:
        raise FetchError(f"data.gov.sg API HTTP {response.status_code}: "
                         f"{body.get('errorMsg') or body.get('name')}")
    return body.get("data") or {}


MIN_DATAGOVSG_WAIT = 12


def datagovsg_polling(settings, name):
    """{'polls': n, 'wait': s} for dataset `name` from settings.yaml datagovsg_polling (the
    dataset's own entry, else `default`). A wait under 12 s is refused."""
    cfg = settings.get("datagovsg_polling") or {}
    entry = cfg.get(name) or cfg.get("default") or {"polls": 5, "wait_s": MIN_DATAGOVSG_WAIT}
    polls, wait = entry["polls"], entry["wait_s"]
    if not (isinstance(polls, int) and polls > 0):
        raise FetchError(f"datagovsg_polling {name}: polls {polls!r} must be a positive integer")
    if not (isinstance(wait, (int, float)) and wait >= MIN_DATAGOVSG_WAIT):
        raise FetchError(f"datagovsg_polling {name}: wait_s {wait!r} is under "
                         f"{MIN_DATAGOVSG_WAIT} s")
    return {"polls": polls, "wait": wait}


def download_datagovsg(url, polls=5, wait=MIN_DATAGOVSG_WAIT, session=None, sleep=time.sleep):
    """data.gov.sg catalogue URL -> dataset id -> initiate-download -> poll-download ->
    short-lived signed file URL. The file extension comes from the signed URL's path."""
    m = DATAGOVSG_ID.search(url)
    if not m:
        raise FetchError("no resultId=d_... in url")
    if wait < MIN_DATAGOVSG_WAIT:
        raise FetchError(f"poll wait {wait} s is under {MIN_DATAGOVSG_WAIT} s")
    dataset = m.group(1)
    s = session or http_session()
    _datagovsg_json(s.get(DATAGOVSG_API.format(dataset, "initiate-download"), timeout=TIMEOUT))
    for _ in range(polls):
        sleep(wait)  # the free API allows about one call every 10 s
        data = _datagovsg_json(s.get(DATAGOVSG_API.format(dataset, "poll-download"),
                                     timeout=TIMEOUT))
        if data.get("url") and data.get("status", "DOWNLOAD_SUCCESS") == "DOWNLOAD_SUCCESS":
            break
    else:
        raise FetchError(f"data.gov.sg download not ready after {polls} polls "
                         f"({polls * wait:g} s)")
    ext = PurePosixPath(urlparse(data["url"]).path).suffix.lstrip(".")
    if not ext:
        raise FetchError("signed download URL has no file extension")
    return [(ext, http_get(s, data["url"], timeout=300).content)], ""


def download_datagovsg_metadata(url, wait=MIN_DATAGOVSG_WAIT, session=None, sleep=time.sleep):
    """One GET of a dataset's metadata (sources.DATAGOVSG_METADATA_URL), saved as JSON: its
    `name` is the dataset name the licence notice needs. Waits first, as the free API allows
    about one call every 10 s and rows are fetched back to back."""
    if not DATAGOVSG_METADATA_ID.fullmatch(url):
        raise FetchError("not a data.gov.sg metadata url")
    s = session or http_session()
    sleep(wait)
    r = s.get(url, timeout=TIMEOUT)
    if not (_datagovsg_json(r).get("name") or "").strip():
        raise FetchError("data.gov.sg metadata has no dataset name")
    return [("json", r.content)], ""


DOWNLOADERS = {"pdf": download_pdf, "html": download_html, "js_page": download_js_page,
               "datagovsg": download_datagovsg,
               "datagovsg_metadata": download_datagovsg_metadata}


# ---------------------------------------------------------------- fetch

@dataclass
class Report:
    label: str
    rows: list = field(default_factory=list)          # (name, message)
    registered: list = field(default_factory=list)    # manifest rows of manual saves
    unregistered: list = field(default_factory=list)  # (path, reason)
    failed: bool = False

    def lines(self):
        out = [f"fetch {self.label}"]
        width = max([len(n) for n, _ in self.rows] + [4])
        out += [f"  {n:<{width}}  {msg}" for n, msg in self.rows]
        out.append("manual saves registered:" + ("" if self.registered else " none"))
        out += [f"  + {r['path']} ({r['source_name']}, retrieved_at {r['retrieved_at']})"
                for r in self.registered]
        out.append("files not in the manifest, not registered:"
                   + ("" if self.unregistered else " none"))
        out += [f"  ? {p}: {why}" for p, why in self.unregistered]
        return out


def save(root, sl, row, files, when, note=""):
    """Write each file with exclusive create, appending its manifest row straight after."""
    folder = sl.row_dir(row)
    targets =[(folder / snapshot_filename(row["name"], when, ext), data) for ext, data in files]
    clash = [rel(root, t) for t, _ in targets if t.exists()]
    if clash:
        raise FetchError(f"already exists, not overwritten: {', '.join(clash)}")
    folder.mkdir(parents=True, exist_ok=True)
    saved = []
    for target, data in targets:
        with open(target, "xb") as f:
            f.write(data)
        entry = {
            "path": rel(root, target), "sha256": manifest.sha256_bytes(data),
            "bytes": len(data), "release": sl.release, "source_name": row["name"],
            "publisher": sl.row_publisher_name(row), "document": "", "source_url": row["url"],
            "retrieved_at": when.isoformat(timespec="seconds"),
            "retrieved_at_basis": "fetch",
            "notes": "; ".join(n for n in (
                "PDF print rendered by Playwright, visual record only"
                if row["kind"] == "js_page" and target.suffix == ".pdf" else "", note) if n),
        }
        manifest.append(root, [entry])
        saved.append(entry)
    return saved


def fetch(root, target, downloaders=None, now=None, settings=None, refetch=None, reason=""):
    """Fetch one list. Raises manifest.ManifestError (nothing written) on a bad manifest
    and ValueError if sources.csv fails validation.

    refetch=<name> downloads only that row, once, whatever its repeat setting, and keeps
    the new files beside the earlier snapshots. Its manifest rows note "refetch" (or
    "refetch: <reason>")."""
    downloaders = downloaders or DOWNLOADERS
    now = now or (lambda: datetime.now(SGT))
    settings = settings or load_settings(root)
    sl = source_list(root, target, settings)
    problems = validate_sources(sl.sources_path, sl.stages, settings["kinds"], columns_for(sl))
    if problems:
        raise ValueError("sources.csv has problems; run check:\n  " + "\n  ".join(problems))
    sources = read_csv(sl.sources_path)[1]
    if refetch:
        match = [s for s in sources if s["name"] == refetch]
        if not match:
            raise ValueError(f"--refetch {refetch!r}: no such row in {sl.sources_path.name}")
        if match[0]["kind"] == "manual":
            raise ValueError(f"--refetch {refetch!r}: kind manual rows are never downloaded")
        if not match[0]["url"]:
            raise ValueError(f"--refetch {refetch!r}: row has no URL")
        sources = match
    refetch_note = (f"refetch: {reason}" if reason else "refetch") if refetch else ""

    rows = manifest.read(root)
    manifest.verify(root, rows)

    report = Report(sl.label)
    report.registered, report.unregistered = find_manual_saves(
        root, sl, sources, rows, now().date().isoformat())
    if report.registered:
        manifest.append(root, report.registered)
        rows += report.registered

    state = release_state(sl)
    passed = passed_stages(settings, state)
    for row in sources:
        name = row["name"]
        snaps = snapshots_of(root, sl, rows, name)
        action = "download" if refetch else plan_row(row, snaps, closed=state == "closed")
        if action == "manual":
            if snaps:
                msg = f"manual: {len(snaps)} registered"
            elif row["stage"] in passed:
                # information only: the release is past this stage (user, 2026-11-07)
                msg = f"manual: none saved; info: {state} release is past the {row['stage']} stage"
            else:
                msg = "manual: none saved yet"
            report.rows.append((name, msg))
        elif action == "closed":
            report.rows.append((name, "closed, not re-fetched"))
        elif action == "no_url":
            report.rows.append((name, "no URL yet"))
        elif action == "skip":
            latest = max(snaps, key=lambda r: r["retrieved_at"])
            report.rows.append((name, f"skipped, snapshot exists: {latest['path']}"))
        else:
            try:
                if row["kind"] == "datagovsg":
                    files, note = downloaders["datagovsg"](
                        row["url"], **datagovsg_polling(settings, name))
                else:
                    files, note = downloaders[row["kind"]](row["url"])
                note = "; ".join(n for n in (note, refetch_note) if n)
                if not refetch and is_unchanged(row, files, snaps):
                    latest = latest_with_ext(snaps, files[0][0])
                    report.rows.append((name, f"unchanged, not kept (same as {latest['path']})"))
                    continue
                saved = save(root, sl, row, files, now(), note)
                rows += saved
                report.rows.append((name, "downloaded: " + ", ".join(s["path"] for s in saved)))
            except (FetchError, requests.RequestException, OSError) as e:
                report.failed = True
                report.rows.append((name, f"FAILED: {e}"))
    return report
