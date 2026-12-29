"""Draws a digital PDF invoice from the synthetic dataset's values, in one of three layouts."""

import datetime as dt
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

LAYOUTS = [
    dict(title="TAX INVOICE", number="Invoice No.", date="Invoice Date", date_format="%d/%m/%Y",
         qty="Qty", rate="Rate", taxable="Taxable", subtotal="Taxable Value",
         round_off="Round Off", total="Grand Total"),
    dict(title="GST INVOICE", number="Bill No.", date="Dated", date_format="%d-%m-%Y",
         qty="Quantity", rate="Price", taxable="Amount", subtotal="Sub Total",
         round_off="Rounding", total="Net Payable"),
    dict(title="INVOICE", number="Ref", date="Date", date_format="%d %b %Y",
         qty="Nos", rate="Unit Price", taxable="Value", subtotal="Total before tax",
         round_off="Adjustment", total="Amount Due"),
]  # fmt: skip


def rupees(value: float) -> str:
    """Indian grouping: 1234567.5 becomes 12,34,567.50."""
    whole, paise = f"{abs(value):.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    sign = "-" if value < 0 else ""
    return f"{sign}{','.join([*groups, tail])}.{paise}"


def make_pdf(invoice: dict, layout: int) -> bytes:
    words = LAYOUTS[layout]
    styles = getSampleStyleSheet()
    supplier, buyer, totals = invoice["supplier"], invoice["buyer"], invoice["totals"]
    date = dt.date.fromisoformat(invoice["invoice_date"]).strftime(words["date_format"])

    head = [
        Paragraph(supplier["name"], styles["Title"]),
        Paragraph(f"{supplier['address']}<br/>GSTIN: {supplier['gstin']}", styles["Normal"]),
        Paragraph(words["title"], styles["Heading2"]),
        Paragraph(
            f"{words['number']}: {invoice['invoice_number']}<br/>{words['date']}: {date}<br/>"
            f"Place of Supply: {invoice['place_of_supply']}",
            styles["Normal"],
        ),
        Spacer(1, 8),
        Paragraph(f"Bill To: {buyer['name']}<br/>GSTIN: {buyer['gstin'] or '-'}", styles["Normal"]),
        Spacer(1, 12),
    ]
    rows = [["#", "Description", "HSN", words["qty"], words["rate"], "GST%", words["taxable"]]]
    for number, item in enumerate(invoice["line_items"], start=1):
        rows.append(
            [
                number,
                item["description"],
                item["hsn_sac"],
                f"{item['quantity']:g}",
                rupees(item["rate"]),
                f"{item['gst_rate']:g}",
                rupees(item["taxable_value"]),
            ]
        )
    items = Table(rows, repeatRows=1)
    items.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5 if layout != 2 else 0, colors.grey)]))

    summary = [[words["subtotal"], rupees(totals["taxable_value"])]]
    for key in ("cgst", "sgst", "igst"):
        if totals.get(key):
            summary.append([key.upper(), rupees(totals[key])])
    if totals.get("round_off"):
        summary.append([words["round_off"], rupees(totals["round_off"])])
    summary.append([words["total"], "Rs. " + rupees(totals["grand_total"])])

    buffer = io.BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4, invariant=True)
    document.build([*head, items, Spacer(1, 12), Table(summary, hAlign="RIGHT")])
    return buffer.getvalue()
