"""Real snapshot excerpts (tests/fixtures/) opened as pipeline documents.

PDF fixtures are single pages; pdf_doc() joins the pages a test needs, in order, into one
temporary PDF, so a case that spans a page break reads exactly as the original does.
"""
from conftest import REPO, local_fixture
from pypdf import PdfReader, PdfWriter

from pipeline import catalogue
from pipeline.documents import HtmlDocument, PdfDocument
from pipeline.manifest import sha256_file

FIXTURES = REPO / "tests" / "fixtures"


def hdb(folder, name):
    """An HDB fixture (not in git): its path, or skip the test when it hasn't been rebuilt."""
    return local_fixture(FIXTURES / folder / name, "HDB")


def pdf_doc(tmp_path, release, pages, stem="annex_a", name="annex_a"):
    writer = PdfWriter()
    for page in pages:
        writer.add_page(PdfReader(hdb(release, f"{stem}_p{page}.pdf")).pages[0])
    path = tmp_path / f"{stem}_{'-'.join(map(str, pages))}.pdf"
    with open(path, "wb") as f:
        writer.write(f)
    return PdfDocument(tmp_path, name, path, sha256_file(path))


def press_release(release):
    return HtmlDocument("press_release", hdb(release, "press_release_body.html"))


def real_catalogue():
    return catalogue.load(REPO)


def documents(tmp_path, release, pages):
    """{source_name: document}: the press release and the given Annex A pages."""
    return {"press_release": press_release(release),
            "annex_a": pdf_doc(tmp_path, release, pages)}
