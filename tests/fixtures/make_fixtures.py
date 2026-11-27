"""Rebuild the test fixtures: real excerpts of the raw snapshots (data/raw/ is not in git).

PDF excerpts are single pages copied with pypdf; tests join consecutive pages back together
when a case spans a page break. HTML excerpts keep a press release's real article body
inside a minimal __NEXT_DATA__ page, written with LF line endings on every platform. Every
excerpt is listed in SOURCES.csv with the raw file's sha256 and page.

These HDB excerpts are not in git (HDB's terms, docs/LEARNINGS.md): run this once after
cloning, with data/raw/ in place, and the tests that need them stop skipping.

    python tests/fixtures/make_fixtures.py
"""
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader, PdfWriter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.documents import NEXT_DATA, HtmlDocument  # noqa: E402

# (release, source name, raw file, pages to excerpt); excerpts are <name>_p<page>.pdf
PDF_PAGES = [
    ("2026-06", "annex_a", "data/raw/hdb/2026-06/launch/annex_a.pdf", [1, 2, 3, 4, 5, 6]),
    ("2026-11", "annex_a", "data/raw/hdb/2026-11/launch/annex_a_2026-11-06T0211.pdf",
     [1, 2, 3, 4, 5, 6, 7]),
    ("2026-02", "annex_a", "data/raw/hdb/2026-02/launch/annex_a_2026-11-06T0212.pdf",
     [1, 2, 3, 4, 5, 6]),
    # Table B(1) (BTO) and Table B(2) (SBF) income ceilings: the SBF table must never match.
    # p1 carries the administrative-annex title; p3 to p4 the financing paragraphs.
    ("2026-02", "annex_b", "data/raw/hdb/2026-02/launch/annex_b_2026-11-06T0218.pdf", [1, 2, 3, 4]),
    ("2026-06", "annex_b", "data/raw/hdb/2026-06/launch/annex_b.pdf", [1, 2, 3, 4]),
    # Table B runs from p1 on to p2 with its header repeated; the note is on p2
    ("2026-11", "annex_b", "data/raw/hdb/2026-11/launch/annex_b_2026-11-06T0211.pdf", [1, 2, 3]),
    # The 22 August 2026 income-ceiling announcement's annexes (block 4)
    ("policy", "income_ceilings_announcement_annex_a",
     "data/raw/hdb/policy/income_ceilings_announcement_annex_a_2026-11-06T0533.pdf", [1]),
    ("policy", "income_ceilings_announcement_annex_b",
     "data/raw/hdb/policy/income_ceilings_announcement_annex_b_2026-11-06T0533.pdf", [1]),
]
# HTML pages whose article body is kept (as for press releases): (folder, fixture, raw)
HTML_BODIES = [
    ("policy", "income_ceilings_announcement_body.html",
     "data/raw/hdb/policy/income_ceilings_announcement_2026-11-06T0533.html"),
]
# Fragments cut verbatim from a large page: (folder, fixture, raw, [(label, start, end)])
# where start/end are regexes; the fragment runs from start's match to end's match.
HTML_FRAGMENTS = [
    ("policy", "classification_excerpt.html",
     "data/raw/hdb/policy/hdb_flat_classification_2026-10-29.html",
     [("Sale Conditions table", r"<table", r"</table>"),
      ("applicability paragraph", r"<p[^>]*>(?=[^<]*For example, flats launched from the October 2024)",
       r"</p>")]),
]
# Rate pages (block 4b): the page minus scripts and styles (HtmlDocument.body of a page with
# no __NEXT_DATA__), kept whole so section order, the as-at lines and the notes are real.
# 2026-02 has two final snapshots with the same figures; 2026-11 is provisional with a CCA table.
RATE_PAGES = [
    ("2026-02", "rates_0212.html", "data/raw/hdb/2026-02/rates/rates_2026-11-06T0212.html"),
    ("2026-02", "rates_0218.html", "data/raw/hdb/2026-02/rates/rates_2026-11-06T0218.html"),
    ("2026-06", "rates_0151.html", "data/raw/hdb/2026-06/rates/rates_2026-11-06T0151.html"),
    ("2026-11", "rates_0212.html", "data/raw/hdb/2026-11/rates/rates_2026-11-06T0212.html"),
]
PRESS_RELEASES = {
    "2026-06": "data/raw/hdb/2026-06/launch/press_release.html",
    "2026-11": "data/raw/hdb/2026-11/launch/press_release_2026-11-06T0211.html",
    "2026-02": "data/raw/hdb/2026-02/launch/press_release_2026-11-06T0218.html",
}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    rows = []
    for release, source_name, raw, pages in PDF_PAGES:
        src = ROOT / raw
        reader = PdfReader(src)
        out_dir = HERE / release
        out_dir.mkdir(exist_ok=True)
        for page in pages:
            writer = PdfWriter()
            writer.add_page(reader.pages[page - 1])
            name = f"{source_name}_p{page}.pdf"
            with open(out_dir / name, "wb") as f:
                writer.write(f)
            rows.append({"fixture": f"{release}/{name}", "raw_file": raw,
                         "raw_sha256": sha256(src), "page": page})
    for release, raw in PRESS_RELEASES.items():
        src = ROOT / raw
        body = HtmlDocument("press_release", src).body
        page = ('<html><body><script id="__NEXT_DATA__" type="application/json">'
                + json.dumps({"props": {"body": body}}) + "</script></body></html>")
        assert NEXT_DATA.search(page)
        name = "press_release_body.html"
        (HERE / release / name).write_text(page, encoding="utf-8", newline="\n")
        rows.append({"fixture": f"{release}/{name}", "raw_file": raw,
                     "raw_sha256": sha256(src), "page": "article body"})
    for folder, name, raw in RATE_PAGES:
        src = ROOT / raw
        body = HtmlDocument("rates", src).body
        assert not NEXT_DATA.search(src.read_text(encoding="utf-8"))
        (HERE / folder / name).write_text(body, encoding="utf-8", newline="\n")
        rows.append({"fixture": f"{folder}/{name}", "raw_file": raw,
                     "raw_sha256": sha256(src), "page": "page without scripts and styles"})
    for folder, name, raw in HTML_BODIES:
        src = ROOT / raw
        body = HtmlDocument("page", src).body
        page = ('<html><body><script id="__NEXT_DATA__" type="application/json">'
                + json.dumps({"props": {"body": body}}) + "</script></body></html>")
        (HERE / folder).mkdir(exist_ok=True)
        (HERE / folder / name).write_text(page, encoding="utf-8", newline="\n")
        rows.append({"fixture": f"{folder}/{name}", "raw_file": raw,
                     "raw_sha256": sha256(src), "page": "article body"})
    for folder, name, raw, cuts in HTML_FRAGMENTS:
        src = ROOT / raw
        text = src.read_text(encoding="utf-8")
        parts = []
        for label, start, end in cuts:
            m = re.search(start, text)
            e = re.compile(end).search(text, m.start())
            parts.append(text[m.start():e.end()])
        (HERE / folder).mkdir(exist_ok=True)
        (HERE / folder / name).write_text("<html><body>\n" + "\n".join(parts)
                                          + "\n</body></html>\n", encoding="utf-8", newline="\n")
        rows.append({"fixture": f"{folder}/{name}", "raw_file": raw, "raw_sha256": sha256(src),
                     "page": "excerpt: " + "; ".join(c[0] for c in cuts)})
    with open(HERE / "SOURCES.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["fixture", "raw_file", "raw_sha256", "page"],
                           lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} fixtures")


if __name__ == "__main__":
    main()
