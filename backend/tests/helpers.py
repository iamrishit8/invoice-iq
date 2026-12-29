import io

from PIL import Image
from reportlab.pdfgen import canvas


def pdf_bytes(lines: list[str], pages: int = 1) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for _ in range(pages):
        for index, line in enumerate(lines):
            pdf.drawString(50, 800 - 16 * index, line)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def png_bytes(width: int = 40, height: int = 20) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    return buffer.getvalue()
