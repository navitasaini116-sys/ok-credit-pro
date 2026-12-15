"""PDF account statement for one customer (reportlab).

Bundled DejaVu Sans is used so the rupee sign renders. reportlab does not do complex-script shaping,
so Devanagari/Tamil etc. names will not render correctly here; if that is needed, switch this module
to an HTML->PDF renderer (WeasyPrint) later.
"""
import io
from datetime import date
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

FONTS = Path(__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("DV", str(FONTS / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DV-B", str(FONTS / "DejaVuSans-Bold.ttf")))

GREEN, RED, GREY = colors.HexColor("#1b7f4b"), colors.HexColor("#c0392b"), colors.HexColor("#555555")


def inr(paise: int) -> str:
    return f"₹{paise / 100:,.2f}"


def build_statement_pdf(shop: str, customer_name: str, customer_phone: str | None, txns: list) -> bytes:
    """txns: list of Transaction objects ordered oldest -> newest."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=18 * mm,
                            title=f"Statement - {customer_name}", author=shop)
    base = getSampleStyleSheet()["Normal"]
    h1 = ParagraphStyle("h1", parent=base, fontName="DV-B", fontSize=16, leading=20)
    body = ParagraphStyle("b", parent=base, fontName="DV", fontSize=9.5, leading=13)
    small = ParagraphStyle("s", parent=body, fontSize=8, textColor=GREY)
    cell = ParagraphStyle("c", parent=body, fontSize=8.5, leading=11)

    total_given = sum(t.amount_paise for t in txns if t.kind == "given")
    total_recv = sum(t.amount_paise for t in txns if t.kind == "received")
    balance = total_given - total_recv

    story = [Paragraph(escape(shop), h1),
             Paragraph("Account Statement", body), Spacer(1, 4 * mm)]
    who = f"<b>Customer:</b> {escape(customer_name)}"
    if customer_phone:
        who += f" &nbsp;&nbsp; <b>Phone:</b> {escape(customer_phone)}"
    story += [Paragraph(who, body),
              Paragraph(f"<b>Generated:</b> {date.today():%d %b %Y}", body), Spacer(1, 5 * mm)]

    # Summary box
    if balance > 0:
        label, colr = "Balance due from customer", RED
    elif balance < 0:
        label, colr = "Advance / owed to customer", GREEN
    else:
        label, colr = "Settled", GREEN
    summary = Table(
        [["Total given (udhar)", "Total received (jama)", label],
         [inr(total_given), inr(total_recv), inr(abs(balance))]],
        colWidths=[60 * mm, 60 * mm, 60 * mm])
    summary.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "DV"), ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("TEXTCOLOR", (0, 0), (-1, 0), GREY),
        ("FONTNAME", (0, 1), (-1, 1), "DV-B"), ("FONTSIZE", (0, 1), (-1, 1), 13),
        ("TEXTCOLOR", (2, 1), (2, 1), colr),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.lightgrey),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f7f7f7")),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story += [summary, Spacer(1, 6 * mm)]

    # Ledger table
    rows = [["Date", "Details", "Given", "Received", "Balance"]]
    run = 0
    for t in txns:
        run += t.amount_paise if t.kind == "given" else -t.amount_paise
        rows.append([f"{t.txn_date:%d %b %Y}", Paragraph(escape(t.note or "-"), cell),
                     inr(t.amount_paise) if t.kind == "given" else "",
                     inr(t.amount_paise) if t.kind == "received" else "",
                     inr(run)])
    if len(rows) == 1:
        rows.append(["", Paragraph("No transactions yet", cell), "", "", ""])
    table = Table(rows, colWidths=[24 * mm, 68 * mm, 28 * mm, 28 * mm, 32 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "DV"), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("FONTNAME", (0, 0), (-1, 0), "DV-B"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaeaea")),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("TEXTCOLOR", (2, 1), (2, -1), RED), ("TEXTCOLOR", (3, 1), (3, -1), GREEN),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.lightgrey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fafafa")]),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story += [table, Spacer(1, 6 * mm),
              Paragraph("This statement is generated from digital ledger records. "
                        "Please contact the shop for any discrepancy.", small)]

    def footer(canvas, d):
        canvas.saveState(); canvas.setFont("DV", 7.5); canvas.setFillColor(GREY)
        canvas.drawString(15 * mm, 10 * mm, f"{shop} · {customer_name}")
        canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
