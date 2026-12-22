"""The sample request, and the correct answers for the three sample PDFs, typed in by hand.

Used for the no-API preview, the tests, and to score the AI in check_accuracy.py.
All suppliers are fictional.
"""
from models import Quote, QuoteLine

REQUEST = [
    {"name": "Nitrile examination gloves, medium", "quantity": 10000, "unit": "pieces"},
    {"name": "Paracetamol 500 mg tablets", "quantity": 50000, "unit": "tablets"},
    {"name": "Oral rehydration salts, 1 litre", "quantity": 5000, "unit": "sachets"},
]
RATES = {"USD": 1.0, "EUR": 1.10, "KES": 0.00775}  # Example rates only


def line(description, item, qty, pack, price, total, shelf, source):
    return QuoteLine(description=description, request_item=item, quantity=qty, pack_size=pack, unit_price=price,
                     line_total=total, shelf_life=shelf, page=1, source_text=source)


ANSWERS = {
    "savanna.pdf": Quote(
        supplier_name="Savanna Sample Medical Ltd", quote_number="SSM-2041", quote_date="2026-12-14",
        valid_until="2027-01-31", currency="KES", freight_cost=0, stated_total=212500, delivery_days=5,
        delivery_terms="Delivered to your Nairobi warehouse", payment_terms="30 days from invoice",
        certifications=["ISO 13485", "WHO GMP"],
        lines=[
            line("Nitrile exam gloves, size M, box of 100", 1, 100, 100, 850, 85000, "36 months", "Nitrile exam gloves, size M, box of 100"),
            line("Paracetamol 500 mg tabs, tin of 1000", 2, 50, 1000, 1150, 57500, "24 months", "Paracetamol 500 mg tabs, tin of 1000"),
            line("ORS sachets for 1 L, box of 100", 3, 50, 100, 1400, 70000, "24 months", "ORS sachets for 1 L, box of 100"),
        ]),
    "danube.pdf": Quote(
        supplier_name="Danube Sample Export GmbH", quote_number="DX/26/778", quote_date="2026-10-30",
        valid_until="2026-11-30", currency="EUR", freight_cost=290, stated_total=1130, delivery_days=28,
        delivery_terms="CPT Nairobi", payment_terms="50% advance, 50% before dispatch",
        certifications=["ISO 9001", "EU GDP"],
        lines=[
            line("Gloves nitrile powder-free M, carton (10 x 100 pcs)", 1, 10, 1000, 48, 480, "60 months", "Gloves nitrile powder-free M, carton (10 x 100 pcs)"),
            line("Paracetamol 500 mg, box of 10 x 10 tablets", 2, 500, 100, 0.72, 360, "36 months", "Paracetamol 500 mg, box of 10 x 10 tablets"),
        ]),
    "lakeside.pdf": Quote(
        supplier_name="Lakeside Sample Traders", quote_number=None, quote_date="2026-12-18",
        valid_until="2027-01-15", currency="USD", freight_cost=0, stated_total=1489, delivery_days=None,
        delivery_terms="Delivery to Nairobi included", payment_terms="Payment on delivery", certifications=[],
        lines=[
            line("Nitrile gloves (medium)", 1, 100, 100, 5.90, 590, None, "100 boxes of nitrile gloves (medium, 100 pieces per box) at $5.90 per box, total $590.00"),
            line("Paracetamol 500 mg", 2, 40, 1000, 8.10, 324, "18 months", "40 tins of paracetamol 500 mg (1,000 tablets per tin) at $8.10 per tin, total $324.00"),
            line("ORS sachets", 3, 5000, 1, 0.095, 475, "20 months", "5,000 ORS sachets, 1 litre, at $0.095 each, total $475.00"),
        ]),
}
