"""quote_in_source: every keyed policy value carries the words it was keyed from.

A row's `source_ref` starts with a snapshot's file name (which must have a manifest row),
then where in it: `p<N>` (PDF page index; several allowed), or for HTML a table or
paragraph label, which is recorded but not used to narrow the search. The `quote` is split
on ' | ' (table cells, or separate printed items), and each piece must appear in the cited
text in order.

Comparison: whitespace is collapsed on both sides, and case and punctuation are kept. If
that fails, the pieces are tried again with all whitespace removed, because PDF text breaks
lines inside words ('3-' / 'room'); such a match is reported as "ignoring line breaks".
Quote marks are compared as one class (' " ‘ ’ “ ”), because HDB prints curly quotes and a
CSV editor often turns typed ones straight. Nothing else is loosened.
"""
import re
from pathlib import PurePosixPath

from pipeline import documents
from pipeline.documents import DocumentError, squash

QUOTE_CHARS = re.compile("[\"'‘’“”]")
PAGE = re.compile(r"\bp(\d+)\b")


def _norm(text):
    return QUOTE_CHARS.sub('"', text)


def split_ref(source_ref):
    """(file name, rest) of a source_ref."""
    ref = (source_ref or "").strip()
    file, _, rest = ref.partition(" ")
    return file, rest.strip()


class QuoteSources:
    """Opens cited snapshots once each. `root` is the repo root."""

    def __init__(self, root):
        self.root = root
        self._cache = {}

    def text(self, source_ref):
        """(cited text, description) or raise DocumentError."""
        file, rest = split_ref(source_ref)
        if not file:
            raise DocumentError("empty source_ref")
        if file not in self._cache:
            row = documents.snapshot_by_file(self.root, file)
            path = self.root / row["path"]
            if PurePosixPath(row["path"]).suffix == ".pdf":
                doc = documents.PdfDocument(self.root, row["source_name"], path, row["sha256"])
                self._cache[file] = ("pdf", [squash(t) for t in doc.page_texts])
                doc.close()
            else:
                self._cache[file] = ("html", documents.page_text(path))
        kind, content = self._cache[file]
        if kind == "html":
            return content, file
        pages = [int(p) for p in PAGE.findall(rest)]
        bad = [p for p in pages if not 1 <= p <= len(content)]
        if bad:
            raise DocumentError(f"{file} has {len(content)} pages, not {bad}")
        if not pages:
            return " ".join(content), f"{file} (all pages)"
        return " ".join(content[p - 1] for p in pages), f"{file} p{','.join(map(str, pages))}"


def find_quote(quote, text):
    """(ok, how): how is 'verbatim', 'ignoring line breaks', or the first missing piece."""
    pieces = [_norm(squash(p)) for p in (quote or "").split(" | ") if squash(p)]
    if not pieces:
        return False, "empty quote"
    hay = _norm(text)
    if _in_order(pieces, hay):
        return True, "verbatim"
    compact = [re.sub(r"\s+", "", p) for p in pieces]
    if _in_order(compact, re.sub(r"\s+", "", hay)):
        return True, "ignoring line breaks"
    for i in range(len(pieces)):
        if not _in_order(compact[:i + 1], re.sub(r"\s+", "", hay)):
            return False, f"not found: {pieces[i]!r}"
    return False, "pieces found but not in order"


def _in_order(pieces, hay):
    at = 0
    for p in pieces:
        i = hay.find(p, at)
        if i < 0:
            return False
        at = i + len(p)
    return True


def rule(sources):
    """A quote_in_source rule function (rules.py signature) bound to `sources`."""
    def quote_in_source(slot, rule_spec, rows, slots):
        field, bad, loose = rule_spec["field"], [], 0
        for r in rows:
            where = f"{r.get('policy_id', '')} {r.get('source_ref', '')}".strip()
            try:
                text, _ = sources.text(r.get("source_ref", ""))
            except DocumentError as e:
                bad.append(f"{where}: {e}")
                continue
            ok, how = find_quote(r.get(field, ""), text)
            if not ok:
                bad.append(f"{where}: {how}")
            elif how != "verbatim":
                loose += 1
        if bad:
            return False, "; ".join(bad)
        return True, (f"{len(rows)} quotes found in their sources"
                      + (f" ({loose} ignoring line breaks)" if loose else ""))
    return quote_in_source
