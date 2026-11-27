"""Block 6: static checks of web/ that don't need a browser (the smoke test does the rest)."""
import hashlib
import re

from conftest import REPO

WEB = REPO / "web"


def test_vendored_files_match_their_recorded_sha256():
    table = (WEB / "vendor" / "SOURCES.md").read_text(encoding="utf-8")
    rows = re.findall(r"\| `([^`]+)` \| (\S+) \| `([0-9a-f]{64})` \|", table)
    assert {name for name, _, _ in rows} == {"d3-7.9.0.min.js", "d3-LICENSE.txt"}
    for name, _, sha in rows:
        assert hashlib.sha256((WEB / "vendor" / name).read_bytes()).hexdigest() == sha, name


def test_page_loads_no_script_or_style_from_another_host():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"<script[^>]+src=\"https?://", html)
    assert not re.search(r"<link[^>]+href=\"https?://", html)


def test_only_onemap_is_contacted():
    """The page's only outside hosts are OneMap's tiles and logo, and SLA's link (Step 6)."""
    hosts = set()
    for f in ("app.js", "panel.js", "index.html"):
        hosts |= set(re.findall(r"https?://([a-z0-9.-]+)", (WEB / f).read_text(encoding="utf-8")))
    assert hosts <= {"www.onemap.gov.sg", "www.sla.gov.sg"}, hosts


def test_page_code_has_no_display_sentences():
    """Wording comes from wording.json: string literals in the page code are identifiers, CSS,
    markup or formats, never a sentence (three or more words starting with a capital)."""
    for f in ("app.js", "panel.js"):
        src = (WEB / f).read_text(encoding="utf-8")
        code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("//"))
        literals = re.findall(r"'([^'\n]*)'", code)
        sentences = [s for s in literals if re.fullmatch(r"[A-Z][a-z]+( [a-z]+){2,}[.!]?", s)]
        assert sentences == [], (f, sentences)


def test_no_credentials_in_the_site():
    for path in WEB.rglob("*"):
        if path.is_file() and path.suffix in {".js", ".html", ".css", ".json"} and "vendor" not in path.parts:
            text = path.read_text(encoding="utf-8").lower()
            for word in ("onemap_email", "onemap_password", "access_token", "bearer "):
                assert word not in text, (path, word)
