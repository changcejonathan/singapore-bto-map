"""The documents a release's extractors read: the latest snapshot of each source, opened.

- A source's snapshots are found through the manifest, as fetch finds them. The latest one
  (by retrieved_at) is used; when a js_page snapshot saved an HTML file and a PDF print at
  the same time, the HTML is the document and the PDF is only a visual record.
- PDF page text is cached in data/cache/text/<sha256>.json, so reruns don't re-parse PDFs.
- HDB press releases keep the article body (with its tables) in the __NEXT_DATA__ JSON.
  Each <table> is returned as a grid, with rowspan and colspan expanded, together with the
  "Table N: ..." title printed just above it. Text inside <sup> (footnote numbers) is kept
  out of the cell text and returned in a parallel grid, so a footnote '1' is never read as
  part of a name.
"""
import html
import json
import re
from dataclasses import dataclass, field
from functools import cached_property
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath

import pdfplumber

from pipeline import manifest

TEXT_EXTS = {".pdf", ".html"}
NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)
TABLE_TITLE = re.compile(r"Table \d+\s*:[^<]*")


class DocumentError(Exception):
    pass


def squash(text):
    """Collapse every run of whitespace to one space and strip the ends."""
    return re.sub(r"\s+", " ", text or "").strip()


def text_cache_dir(root):
    return root / "data" / "cache" / "text"


# ---------------------------------------------------------------- snapshots

def latest_snapshots(root, release, stage="launch"):
    """{source_name: manifest row} of the latest text-bearing snapshot of each source
    saved under data/raw/hdb/<release>/<stage>/."""
    return _latest_under(root, f"data/raw/hdb/{release}/{stage}/")


def latest_policy_snapshots(root):
    """{source_name: manifest row} of the latest snapshot of each policy source."""
    return _latest_under(root, "data/raw/hdb/policy/")


def all_snapshots(root, release, stage):
    """Every text-bearing snapshot under data/raw/hdb/<release>/<stage>/, oldest first. Where
    a js_page fetch saved an HTML file and a PDF print together, only the HTML is listed."""
    prefix = f"data/raw/hdb/{release}/{stage}/"
    rows = [r for r in manifest.read(root)
            if r["path"].startswith(prefix) and PurePosixPath(r["path"]).suffix in TEXT_EXTS]
    html_at = {(r["source_name"], r["retrieved_at"]) for r in rows if r["path"].endswith(".html")}
    rows = [r for r in rows if r["path"].endswith(".html")
            or (r["source_name"], r["retrieved_at"]) not in html_at]
    return sorted(rows, key=lambda r: (r["retrieved_at"], r["path"]))


def snapshot_by_file(root, file_name):
    """The manifest row of the snapshot with this file name, or raise DocumentError."""
    rows = [r for r in manifest.read(root) if PurePosixPath(r["path"]).name == file_name]
    if len(rows) != 1:
        raise DocumentError(f"{file_name}: {len(rows)} manifest rows have this file name")
    return rows[0]


def _latest_under(root, prefix):
    by_name = {}
    for row in manifest.read(root):
        if row["path"].startswith(prefix) and PurePosixPath(row["path"]).suffix in TEXT_EXTS:
            by_name.setdefault(row["source_name"], []).append(row)
    out = {}
    for name, rows in by_name.items():
        newest = max(r["retrieved_at"] for r in rows)
        same = [r for r in rows if r["retrieved_at"] == newest]
        html_rows = [r for r in same if r["path"].endswith(".html")]
        chosen = html_rows or same
        if len(chosen) != 1:
            raise DocumentError(f"{name}: {len(chosen)} snapshots share retrieved_at {newest}")
        out[name] = chosen[0]
    return out


def open_document(root, row):
    path = root / row["path"]
    if path.suffix == ".pdf":
        return PdfDocument(root, row["source_name"], path, row["sha256"])
    return HtmlDocument(row["source_name"], path)


# ---------------------------------------------------------------- PDF

@dataclass
class PdfDocument:
    root: Path
    name: str
    path: Path
    sha256: str
    kind: str = "pdf"
    _pdf: object = field(default=None, repr=False)

    @property
    def file(self):
        return self.path.name

    @cached_property
    def page_texts(self):
        """Text of every page (pdfplumber extract_text), cached by sha256."""
        cache = text_cache_dir(self.root) / f"{self.sha256}.json"
        if cache.exists():
            return json.loads(cache.read_text(encoding="utf-8"))["pages"]
        pages = [p.extract_text() or "" for p in self.pdf.pages]
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"file": self.path.name, "pages": pages}), encoding="utf-8")
        return pages

    @property
    def pdf(self):
        if self._pdf is None:
            self._pdf = pdfplumber.open(self.path)
        return self._pdf

    def page(self, number):
        """pdfplumber page by 1-based PDF page index."""
        return self.pdf.pages[number - 1]

    def close(self):
        if self._pdf is not None:
            self._pdf.close()
            self._pdf = None


# ---------------------------------------------------------------- HTML

@dataclass(frozen=True)
class HtmlTable:
    title: str      # the "Table N: ..." text just above the table, or ""
    rows: list      # grid of cell text without <sup> text, spans expanded
    sups: list      # same shape: the cell's <sup> text, or ""
    number: int     # 1-based position among the body's tables


class TableGrid(HTMLParser):
    """Collect <table> elements as grids of cell text, expanding rowspan and colspan.
    Each table's title is the last 'Table N: ...' text between it and the previous table."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self._rows, self._cell, self._span = [], None, None, None
        self._sup, self._in_sup, self._between = None, 0, []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._rows = []
        elif tag == "tr" and self._rows is not None:
            self._rows.append([])
        elif tag in ("td", "th") and self._rows is not None:
            a = dict(attrs)
            self._cell, self._sup = [], []
            self._span = (int(a.get("rowspan") or 1), int(a.get("colspan") or 1))
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")
        elif tag == "sup":
            self._in_sup += 1

    def handle_data(self, data):
        if self._cell is not None:
            (self._sup if self._in_sup else self._cell).append(data)
        elif self._rows is None:
            self._between.append(data)

    def handle_endtag(self, tag):
        if tag == "sup":
            self._in_sup = max(0, self._in_sup - 1)
        elif tag in ("td", "th") and self._cell is not None:
            cell = (squash("".join(self._cell)), squash("".join(self._sup)))
            self._rows[-1].append((cell, *self._span))
            self._cell = None
        elif tag == "table" and self._rows is not None:
            titles = TABLE_TITLE.findall(squash(" ".join(self._between)))
            grid = self._expand(self._rows)
            self.tables.append(HtmlTable(squash(titles[-1]) if titles else "",
                                         [[c[0] for c in r] for r in grid],
                                         [[c[1] for c in r] for r in grid], len(self.tables) + 1))
            self._rows, self._between = None, []

    @staticmethod
    def _expand(rows):
        grid, pending = [], {}  # pending[col] = (cell, rows_left)
        for row in rows:
            out, cells, col = [], list(row), 0
            while cells or col in pending:
                if col in pending:
                    text, left = pending[col]
                    out.append(text)
                    if left > 1:
                        pending[col] = (text, left - 1)
                    else:
                        del pending[col]
                    col += 1
                    continue
                text, rowspan, colspan = cells.pop(0)
                for _ in range(colspan):
                    out.append(text)
                    if rowspan > 1:
                        pending[col] = (text, rowspan - 1)
                    col += 1
            grid.append(out)
        return grid


TABLE_MARK = "\x00table "
# Elements whose start and end break a line in HtmlDocument.lines.
BLOCK_TAGS = {"address", "article", "aside", "blockquote", "br", "button", "dd", "details", "div",
              "dl", "dt", "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5",
              "h6", "header", "hr", "li", "main", "nav", "ol", "p", "section", "summary", "ul"}


class LineSplitter(HTMLParser):
    """Text lines of an HTML body in reading order: block elements break lines, and each
    top-level <table> becomes one marker line TABLE_MARK + its 1-based number (its text is
    in HtmlDocument.tables, not here)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines, self.depth, self.tables = [""], 0, 0

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            if self.depth == 0:
                self.tables += 1
                self.lines += [f"{TABLE_MARK}{self.tables}", ""]
            self.depth += 1
        elif self.depth == 0 and tag in BLOCK_TAGS:
            self.lines.append("")

    def handle_endtag(self, tag):
        if tag == "table":
            self.depth = max(0, self.depth - 1)
        elif self.depth == 0 and tag in BLOCK_TAGS:
            self.lines.append("")

    def handle_data(self, data):
        if self.depth == 0:
            self.lines[-1] += data


def html_text(fragment):
    """Visible text of an HTML fragment, whitespace collapsed."""
    return squash(html.unescape(re.sub(r"<[^>]+>", " ", fragment)))


def page_text(path):
    """Visible text of a whole saved HTML page (scripts, styles and comments dropped),
    whitespace collapsed. Unlike HtmlDocument.text this never narrows to an article body,
    so it works for any page, including js_page captures."""
    page = Path(path).read_text(encoding="utf-8")
    page = re.sub(r"<(script|style|noscript).*?</>", " ", page, flags=re.S | re.I)
    page = re.sub(r"<!--.*?-->", " ", page, flags=re.S)
    return html_text(page)


@dataclass
class HtmlDocument:
    name: str
    path: Path
    kind: str = "html"

    @property
    def file(self):
        return self.path.name

    @cached_property
    def body(self):
        """The article body: the one __NEXT_DATA__ string holding a <table>, or the
        whole page when there is no __NEXT_DATA__."""
        page = self.path.read_text(encoding="utf-8")
        m = NEXT_DATA.search(page)
        if not m:
            return re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S)
        bodies = []

        def walk(o):
            if isinstance(o, dict):
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
            elif isinstance(o, str) and "<table" in o:
                bodies.append(o)

        walk(json.loads(m.group(1)))
        if len(bodies) != 1:
            raise DocumentError(f"{self.file}: expected 1 article body with tables in "
                                f"__NEXT_DATA__, found {len(bodies)}")
        return bodies[0]

    @cached_property
    def tables(self):
        parser = TableGrid()
        parser.feed(self.body)
        return parser.tables

    @cached_property
    def text(self):
        return html_text(self.body)

    @cached_property
    def lines(self):
        """[str]: the body's text lines (whitespace collapsed, blanks dropped), with one
        TABLE_MARK line per top-level table, numbered as in `tables`."""
        parser = LineSplitter()
        parser.feed(self.body)
        if parser.tables != len(self.tables):
            raise DocumentError(f"{self.file}: {parser.tables} top-level tables, but "
                                f"{len(self.tables)} parsed (nested tables?)")
        return [s for s in (squash(x) for x in parser.lines) if s]

    def close(self):
        pass
