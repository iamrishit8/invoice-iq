"""The committed demo invoices: readable without OCR, and flagged only where intended."""

from app.checks import review_reasons
from app.ingest import ingest
from app.schemas import InvoiceFields
from evals.fetch_data import to_label
from evals.make_samples import INVOICES, SAMPLES


def test_every_sample_is_read_as_text() -> None:
    files = sorted(SAMPLES.glob("*.pdf"))

    assert len(files) == len(INVOICES)
    assert {ingest(path.read_bytes()).source_kind for path in files} == {"pdf_text"}


def test_only_the_last_sample_needs_review() -> None:
    flags = [review_reasons(InvoiceFields.model_validate(to_label(data))) for data in INVOICES]

    assert flags == [[], [], [], [], ["total_mismatch"]]
