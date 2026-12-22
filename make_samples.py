"""Create the three fictional supplier quotes in samples/."""
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).parent / "samples"
S = getSampleStyleSheet()


def build(name, parts):
    story = []
    for part in parts:
        if isinstance(part, list):
            table = Table(part, repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8),
                                       ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke)]))
            story.append(table)
        else:
            style, text = part if isinstance(part, tuple) else ("BodyText", part)
            story.append(Paragraph(text, S[style]))
        story.append(Spacer(1, 8))
    story.append(Paragraph("SAMPLE DOCUMENT. This supplier is fictional.", S["Italic"]))
    SimpleDocTemplate(str(OUT / name), pagesize=A4, title=name).build(story)


OUT.mkdir(exist_ok=True)
build("savanna.pdf", [
    ("Title", "Savanna Sample Medical Ltd"), "Quotation SSM-2041 | Date: 14 December 2026 | Valid until: 31 January 2027",
    [["Item", "Qty", "Unit price (KES)", "Total (KES)", "Shelf life"],
     ["Nitrile exam gloves, size M, box of 100", "100", "850.00", "85,000.00", "36 months"],
     ["Paracetamol 500 mg tabs, tin of 1000", "50", "1,150.00", "57,500.00", "24 months"],
     ["ORS sachets for 1 L, box of 100", "50", "1,400.00", "70,000.00", "24 months"],
     ["", "", "Grand total", "212,500.00", ""]],
    "Delivered to your Nairobi warehouse within 5 days of order. Delivery is free.",
    "Payment: 30 days from invoice.", "Certificates: ISO 13485, WHO GMP."])
build("danube.pdf", [
    ("Title", "Danube Sample Export GmbH"), "Offer DX/26/778, 30.10.2026. This offer is valid until 30.11.2026.",
    [["Pos", "Article", "Qty", "EUR / unit", "EUR", "Shelf life"],
     ["1", "Gloves nitrile powder-free M, carton (10 x 100 pcs)", "10", "48,00", "480,00", "60 months"],
     ["2", "Paracetamol 500 mg, box of 10 x 10 tablets", "500", "0,72", "360,00", "36 months"],
     ["", "Freight CPT Nairobi", "", "", "290,00", ""], ["", "Total", "", "", "1.130,00", ""]],
    "Delivery time: 21 to 28 days after payment. Terms: CPT Nairobi.",
    "Payment: 50% advance, 50% before dispatch.", "We are certified to ISO 9001 and EU GDP."])
build("lakeside.pdf", [
    ("Heading2", "Lakeside Sample Traders"), "18 December 2026", "Dear Sir or Madam,",
    "Thank you for your enquiry. We are happy to offer the following in US dollars:",
    "100 boxes of nitrile gloves (medium, 100 pieces per box) at $5.90 per box, total $590.00.",
    "40 tins of paracetamol 500 mg (1,000 tablets per tin) at $8.10 per tin, total $324.00. Shelf life 18 months.",
    "5,000 ORS sachets, 1 litre, at $0.095 each, total $475.00. Shelf life 20 months.",
    "The full amount is $1,489.00. Delivery to Nairobi is included. Payment on delivery.",
    "These prices hold until 15 January 2027.", "Kind regards,<br/>Sales team"])
print("Created", ", ".join(sorted(p.name for p in OUT.glob("*.pdf"))))
