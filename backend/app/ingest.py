"""Turns an uploaded file into what the model will read. No LLM calls here."""

import base64
import hashlib
import io
import threading
from dataclasses import dataclass
from typing import Literal

import pypdfium2 as pdfium
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 5
MAX_PIXELS = 50_000_000
LONG_SIDE = 1600
# A page with less text than this is treated as a scan.
MIN_CHARS_PER_PAGE = 100

# PDFium is not thread-safe, and ingest runs in worker threads.
_pdfium_lock = threading.Lock()


class BadFile(ValueError):
    """The upload cannot be processed. The message is safe to show the user."""


@dataclass(frozen=True)
class Document:
    sha256: str
    source_kind: Literal["pdf_text", "image"]
    text: str | None = None
    images: tuple[str, ...] = ()  # data: URLs


def ingest(data: bytes) -> Document:
    if not data:
        raise BadFile("The file is empty.")
    if len(data) > MAX_BYTES:
        raise BadFile("The file is larger than 10 MB.")
    digest = hashlib.sha256(data).hexdigest()

    if data.startswith(b"%PDF-"):
        with _pdfium_lock:
            return _read_pdf(data, digest)
    if data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
        return Document(digest, "image", images=(_read_image(data),))
    raise BadFile("Only PDF, JPEG and PNG files are accepted.")


def _read_pdf(data: bytes, digest: str) -> Document:
    try:
        pdf = pdfium.PdfDocument(data)
        page_count = len(pdf)
    except pdfium.PdfiumError as error:
        raise BadFile("The PDF is damaged or password protected.") from error
    try:
        if page_count > MAX_PAGES:
            raise BadFile(f"The PDF has more than {MAX_PAGES} pages.")
        pages = [pdf[i] for i in range(page_count)]
        texts = [page.get_textpage().get_text_bounded().strip() for page in pages]
        if all(len(text) >= MIN_CHARS_PER_PAGE for text in texts):
            return Document(digest, "pdf_text", text="\n\n".join(texts))
        images = []
        for page in pages:
            scale = min(LONG_SIDE / max(page.get_size()), 4)
            images.append(_to_data_url(page.render(scale=scale).to_pil()))
        return Document(digest, "image", images=tuple(images))
    finally:
        pdf.close()


def _read_image(data: bytes) -> str:
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > MAX_PIXELS:
            raise BadFile("The image has too many pixels.")
        # Phone photos are often stored sideways with a rotation tag.
        image = ImageOps.exif_transpose(image)
        return _to_data_url(image)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise BadFile("The image is damaged.") from error


def _to_data_url(image: Image.Image) -> str:
    image = image.convert("RGB")
    image.thumbnail((LONG_SIDE, LONG_SIDE))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()
