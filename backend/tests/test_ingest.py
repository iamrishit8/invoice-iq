import pytest

from app.ingest import BadFile, ingest
from tests.helpers import pdf_bytes, png_bytes


def test_digital_pdf_is_read_as_text() -> None:
    document = ingest(pdf_bytes(["TAX INVOICE  Acme Traders  Total 1180.00"] * 4))

    assert document.source_kind == "pdf_text"
    assert "Acme Traders" in document.text
    assert document.images == ()


def test_pdf_without_text_and_images_are_read_as_images() -> None:
    for data in (pdf_bytes([]), png_bytes()):
        document = ingest(data)

        assert document.source_kind == "image"
        assert document.images[0].startswith("data:image/jpeg;base64,")


@pytest.mark.parametrize(
    "data", [b"", b"hello", b"%PDF-broken", pdf_bytes(["x"], pages=6), b"x" * (11 * 1024 * 1024)]
)
def test_bad_files_are_refused(data: bytes) -> None:
    with pytest.raises(BadFile):
        ingest(data)
