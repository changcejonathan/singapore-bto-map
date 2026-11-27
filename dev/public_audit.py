"""Audit a public export before it leaves the private repository. Exit 0 only with zero hits.

    git archive --format=tar main | tar -x -C <empty folder>
    python dev/public_audit.py <that folder>

Run from the private repository's root, inside the activated env: the checks read local files
that are never exported (data/cache/onemap/, poc_pipeline/, .env, git config). Read-only;
prints where each hit is, never a secret's value.

1. OneMap coordinates. Every point OneMap returned to this project: search results
   (LATITUDE/LONGITUDE, and the SVY21 X/Y), walking routes (the decoded route_geometry, each
   instruction's point, and the route params, some of which were OneMap points before the
   OSM pivot), the walk reference and validation files' OneMap routes, and the PoC's OneMap
   points, starts and routes. Points whose provenance is ours are left out: the current site
   points (data/curated/site_locations.csv, rule v3 from OSM) and the data.gov.sg MRT exits,
   which OneMap's routes echo back. A hit is a value with 8 or more decimals found anywhere
   (OneMap's search results and SVY21 values), or a point's latitude and longitude written
   next to each other with 5 or more decimals. Looser rules match OSM coordinates by chance:
   a 7-decimal OSM value ending in 0 equals some 6-decimal OneMap value often enough. A
   OneMap point rounded to 4 decimals or fewer (about 10 m) isn't detected.
2. OneMap figures. Each project's OneMap walk metres, seconds and minutes (walk reference,
   validation, PoC walks). A hit is the number on a line that also names the project; minutes,
   and any figure under 1,000, count only on a line that also says OneMap (a project's "82"
   years of lease or "232" rental flats otherwise match a short walk's seconds or metres).
   One-digit metres and seconds are skipped: they identify nothing.
3. Secrets: the values in the local .env, key and token patterns, private-key blocks, signed
   URLs, and any file named .env.
4. Local paths: Windows and Unix home folders, AppData, temp and scratchpad folders.
5. Email addresses other than GitHub noreply ones, and explicitly the addresses in the local
   git config and the private history's authors.
6. Files: no PDF or Office document, no HTML besides web/index.html and dev/preview_map.html,
   nothing over 2 MB, nothing from data/raw/, data/cache/ or poc_pipeline/.
"""
import csv
import glob
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ONEMAP = ROOT / "data" / "cache" / "onemap"
POC = ROOT / "poc_pipeline"
NUM = re.compile(r"-?\d+\.\d+")
PAIR_DECIMALS = 5     # a matching pair needs one value at this precision (about 1 m) or finer
SINGLE_DECIMALS = 8   # a value matches alone at this precision (search results, SVY21 X/Y)
HTML_ALLOWED = {"web/index.html", "dev/preview_map.html"}
MAX_BYTES = 2_000_000
SELF = "dev/public_audit.py"   # exempt from the pattern, path and email checks (its own regexes)
csv.field_size_limit(1 << 30)


def canon(s):
    """A coordinate as written, without trailing zeros: '1.4602100' and '1.46021' match."""
    s = str(s).strip()
    return s.rstrip("0").rstrip(".") if "." in s else s


def decimals(s):
    return len(s.split(".")[1]) if "." in s else 0


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def decode_polyline(text, precision=5):
    """Google's encoded polyline (OneMap's route_geometry) to [(lat, lon)] as strings."""
    out, i, lat, lon, f = [], 0, 0, 0, 10 ** precision
    while i < len(text):
        vals = []
        for _ in range(2):
            shift = result = 0
            while True:
                b = ord(text[i]) - 63
                i += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            vals.append(~(result >> 1) if result & 1 else result >> 1)
        lat, lon = lat + vals[0], lon + vals[1]
        out.append((f"{lat / f:.{precision}f}", f"{lon / f:.{precision}f}"))
    return out


# ------------------------------------------------------------------ what counts as OneMap's
def onemap_points():
    """{(lat, lon)} as canonical strings, plus single values (SVY21 X/Y) to match alone."""
    pts, singles = set(), set()
    for p in glob.glob(str(ONEMAP / "search" / "*.json")):
        for r in json.loads(Path(p).read_text(encoding="utf-8")).get("response", {}).get("results", []):
            pts.add((canon(r["LATITUDE"]), canon(r["LONGITUDE"])))
            singles |= {canon(r["X"]), canon(r["Y"])}
    for p in glob.glob(str(ONEMAP / "route_walk" / "*.json")):
        d = json.loads(Path(p).read_text(encoding="utf-8"))
        for k in ("start", "end"):
            pts.add(tuple(canon(v) for v in d["params"][k].split(",")))
        resp = d.get("response", {})
        pts |= {(canon(a), canon(b)) for a, b in decode_polyline(resp.get("route_geometry", ""))}
        for ins in resp.get("route_instructions", []):
            pts.add(tuple(canon(v) for v in ins[3].split(",")))
    for p in glob.glob(str(ONEMAP / "walk_*.csv")):
        for r in read_csv(p):
            for col in ("onemap_route", "route"):
                if r.get(col, "").startswith("[["):
                    pts |= {(canon(lat), canon(lon)) for lon, lat in json.loads(r[col])}
    if POC.exists():
        for r in read_csv(POC / "manual" / "projects.csv"):
            pts.add((canon(r["lat"]), canon(r["lon"])))
        for f in json.loads((POC / "walk_routes.geojson").read_text(encoding="utf-8"))["features"]:
            lon, lat = f["properties"]["onemap_start"]
            pts.add((canon(lat), canon(lon)))
            pts |= {(canon(b), canon(a)) for a, b in f["geometry"]["coordinates"]}
        for f in json.loads((POC / "site_polygons.geojson").read_text(encoding="utf-8"))["features"]:
            for lon, lat in f["properties"].get("onemap_points_outside", []):
                pts.add((canon(lat), canon(lon)))
    return pts, singles


def our_points():
    """Points whose provenance is ours (OSM site points, data.gov.sg exits)."""
    ours = {(canon(r["lat"]), canon(r["lon"])) for r in read_csv(ROOT / "data/curated/site_locations.csv")}
    ours |= {(canon(r["lat"]), canon(r["lon"]))
             for r in read_csv(ROOT / "data/processed/site_inputs/mrt_exits.csv")}
    return ours


def onemap_figures():
    """[(project name or id, value, kind)] for each project's OneMap walk figures."""
    out = set()
    cols = {"walk_metres": "metres", "walk_seconds": "seconds", "onemap_metres": "metres",
            "onemap_seconds": "seconds", "onemap_walk_metres": "metres",
            "onemap_route_metres": "metres", "walk_minutes": "minutes", "onemap_minutes": "minutes"}
    files = [p for p in glob.glob(str(ONEMAP / "walk_*.csv")) if "notes" not in p]
    if POC.exists():
        files.append(str(POC / "walk_to_mrt.csv"))
    for p in files:
        rows = read_csv(p)
        onemap_only = "walk_validation" in p     # its walk_* columns are OSM's; onemap_* are OneMap's
        for r in rows:
            for col, kind in cols.items():
                if onemap_only and not col.startswith("onemap"):
                    continue
                if r.get(col, "") not in ("", None):
                    for who in (r.get("project_name"), r.get("project_id")):
                        if who:
                            out.add((who, str(r[col]).split(".")[0], kind))
    return sorted(out)


# ------------------------------------------------------------------ the checks
def text_files(export):
    for p in sorted(export.rglob("*")):
        if p.is_file():
            yield p, p.relative_to(export).as_posix()


def check_files(export, hits):
    for p, rel in text_files(export):
        ext = p.suffix.lower()
        if ext in (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx"):
            hits.append(("files", rel, "document file"))
        if ext in (".html", ".htm") and rel not in HTML_ALLOWED:
            hits.append(("files", rel, "HTML file not on the allowed list"))
        if p.stat().st_size > MAX_BYTES:
            hits.append(("files", rel, f"{p.stat().st_size:,} bytes"))
        if rel.startswith(("data/raw/", "data/cache/", "poc_pipeline/")) or p.name == ".env":
            hits.append(("files", rel, "must not be exported"))


def check_coordinates(rel, text, pts_by_lat, singles, hits):
    tokens = [(m.start(), canon(m.group())) for m in NUM.finditer(text)]
    for at, value in tokens:
        if value in singles:
            hits.append(("onemap coordinates", rel, f"OneMap value at char {at} ({decimals(value)} decimals)"))
    # Coordinates are written as adjacent numbers (lat,lon or lon,lat): a OneMap point is a
    # hit when its two values are neighbours, one of them with 5 or more decimals.
    for (a_at, a), (_, b) in zip(tokens, tokens[1:]):
        for lat, lon in ((a, b), (b, a)):
            if lon in pts_by_lat.get(lat, ()) and max(decimals(lat), decimals(lon)) >= PAIR_DECIMALS:
                hits.append(("onemap coordinates", rel, f"OneMap point at char {a_at}"))


def check_figures(rel, text, figures, hits):
    lines = text.splitlines()
    for who, value, kind in figures:
        if int(value) < 10 and kind != "minutes":
            continue    # one-digit metres or seconds (Bayshore Sails' 4 s) identify nothing
        # The number on its own: not part of a longer number ("705" in "705,000" or "1.705").
        pat = re.compile(rf"(?<![\d.,]){re.escape(value)}(?![\d]|[.,]\d)"
                         rf"|(?<![\d.,]){re.escape(f'{int(value):,}')}(?![\d]|[.,]\d)")
        for i, line in enumerate(lines, 1):
            short = kind == "minutes" or int(value) < 1000   # common numbers: need "OneMap" too
            if who in line and pat.search(line) and (not short or "onemap" in line.lower()):
                hits.append(("onemap figures", f"{rel}:{i}", f"{who}: OneMap {kind} figure"))


def secret_patterns():
    pats = [r"AKIA[0-9A-Z]{16}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"gh[pousr]_[A-Za-z0-9]{30,}",
            r"github_pat_[A-Za-z0-9_]{20,}", r"xox[abpr]-[A-Za-z0-9-]{10,}", r"X-Amz-(Signature|Credential)",
            r"Bearer\s+[A-Za-z0-9._-]{20,}",
            r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}"]
    env = ROOT / ".env"
    values = []
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            v = v.strip().strip("'\"")
            if len(v) >= 8 and not line.lstrip().startswith("#"):
                values.append(v)
    return [re.compile(p) for p in pats], values


def private_emails():
    out = set()
    for args in (["config", "user.email"], ["log", "--format=%ae%n%ce"]):
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
        out |= {e.strip().lower() for e in r.stdout.splitlines() if "@" in e}
    return {e for e in out if not e.endswith("@users.noreply.github.com")}


LOCAL_PATH = re.compile(r"(?i)([a-z]:[\\/]+users[\\/]|/c/users/|\bappdata\b|/home/[a-z]|/users/[a-z][\w.-]*/"
                        r"|[\\/]temp[\\/]claude|scratchpad[\\/])")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
EMAIL_OK = re.compile(r"(?i)(@users\.noreply\.github\.com|^noreply@anthropic\.com$|^git@github\.com$)")


def main(export):
    export = Path(export).resolve()
    if not export.is_dir() or (export / ".git").exists() or export == ROOT:
        sys.exit("give the extracted export folder (no .git), not the repository")
    hits = []
    pts, singles = onemap_points()
    ours = our_points()
    pts -= ours
    singles |= {v for p in pts for v in p}
    singles = {v for v in singles if decimals(v) >= SINGLE_DECIMALS} - {v for p in ours for v in p}
    pts_by_lat = {}
    for lat, lon in pts:
        pts_by_lat.setdefault(lat, set()).add(lon)
    figures = onemap_figures()
    patterns, env_values = secret_patterns()
    emails = private_emails()
    print(f"reference: {len(pts):,} OneMap points, {len(singles):,} single values, "
          f"{len(ours)} of our points left out, {len(figures):,} OneMap figures, "
          f"{len(env_values)} .env values, {len(emails)} private addresses")

    check_files(export, hits)
    n = 0
    for p, rel in text_files(export):
        text = p.read_bytes().decode("utf-8", errors="ignore")
        n += 1
        check_coordinates(rel, text, pts_by_lat, singles, hits)
        check_figures(rel, text, figures, hits)
        own = rel == SELF   # this script's own patterns would match the path and email checks
        for i, line in enumerate(text.splitlines(), 1):
            if any(v in line for v in env_values):
                hits.append(("secrets", f"{rel}:{i}", ".env value"))
            for pat in patterns:
                if pat.search(line) and not own:
                    hits.append(("secrets", f"{rel}:{i}", f"pattern {pat.pattern[:30]}"))
            if own:
                continue
            if LOCAL_PATH.search(line):
                hits.append(("local paths", f"{rel}:{i}", LOCAL_PATH.search(line).group()))
            for e in EMAIL.findall(line):
                if e.lower() in emails or not EMAIL_OK.search(e):
                    hits.append(("email", f"{rel}:{i}", "private address" if e.lower() in emails else e))
    print(f"scanned {n} files in {export} ({SELF} exempt from the pattern, path and email "
          f"checks only: they would match its own regexes)")
    for check in ("onemap coordinates", "onemap figures", "secrets", "local paths", "email", "files"):
        mine = [h for h in hits if h[0] == check]
        print(f"  {check}: {len(mine)} hits")
        for _, where, what in mine[:50]:
            print(f"    {where}: {what}")
    print("AUDIT PASSED: zero hits" if not hits else f"AUDIT FAILED: {len(hits)} hits")
    return 1 if hits else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
