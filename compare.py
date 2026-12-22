"""Compare extracted quotes. Plain Python: no AI does any of the maths or checks here."""
from datetime import date


def close(a, b):
    """Equal, allowing for rounding of a cent or 0.1%."""
    return abs(a - b) <= max(0.01, abs(b) * 0.001)


def compare_quote(quote, request_items, rates, today):
    """rates: value of one unit of each currency in USD, e.g. {"USD": 1, "EUR": 1.1}."""
    flags = []
    currency = (quote.currency or "").upper()
    rate = rates.get(currency)
    if not currency:
        flags.append("Currency is not stated")
    elif rate is None:
        flags.append(f"No exchange rate entered for {currency}")

    cells = []
    for number, item in enumerate(request_items, 1):
        matches = [line for line in quote.lines if line.request_item == number]
        if not matches:
            flags.append(f"{item['name']}: not quoted")
            cells.append(None)
            continue
        if len(matches) > 1:
            flags.append(f"{item['name']}: {len(matches)} lines match. The first is used, check the others")
        line = matches[0]
        each = cost = None
        if line.unit_price is None:
            flags.append(f"{item['name']}: no price")
        elif not line.pack_size:
            flags.append(f"{item['name']}: pack size is unclear, so prices can't be compared")
        elif rate is not None:
            each = line.unit_price / line.pack_size * rate
            cost = each * item["quantity"]
        if line.quantity is None:
            flags.append(f"{item['name']}: no quantity")
        elif line.pack_size and line.quantity * line.pack_size < item["quantity"]:
            offered = line.quantity * line.pack_size
            flags.append(f"{item['name']}: only {offered:,.0f} of {item['quantity']:,} {item['unit']} offered")
        if not line.shelf_life:
            flags.append(f"{item['name']}: shelf life is not stated")
        cells.append({"line": line, "each": each, "cost": cost, "lowest": False, "over": None})

    # Does the supplier's own arithmetic add up?
    for line in quote.lines:
        if None not in (line.quantity, line.unit_price, line.line_total):
            expected = line.quantity * line.unit_price
            if not close(line.line_total, expected):
                flags.append(f"{line.description}: line total is {line.line_total:,.2f}, but should be {expected:,.2f}")
    totals = [line.line_total for line in quote.lines]
    if quote.stated_total is None:
        flags.append("Grand total is not stated")
    elif totals and None not in totals:
        expected = sum(totals) + (quote.freight_cost or 0)
        if not close(quote.stated_total, expected):
            flags.append(f"Grand total is {quote.stated_total:,.2f}, but the lines add up to {expected:,.2f}")

    if quote.valid_until is None:
        flags.append("Validity date is not stated")
    else:
        try:
            if date.fromisoformat(quote.valid_until) < today:
                flags.append(f"Quote expired on {quote.valid_until}")
        except ValueError:
            flags.append(f"Validity date could not be read: {quote.valid_until}")
    if quote.freight_cost is None:
        flags.append("Freight cost is not stated")
    if quote.delivery_days is None:
        flags.append("Delivery time is not stated")
    if not quote.payment_terms:
        flags.append("Payment terms are not stated")
    if not quote.certifications:
        flags.append("No quality certificates mentioned")

    complete = all(cell and cell["cost"] is not None for cell in cells)
    total = None
    if complete:
        total = sum(cell["cost"] for cell in cells) + (quote.freight_cost or 0) * rate
    return {"quote": quote, "cells": cells, "flags": flags, "total": total, "lowest": False, "over": None}


def mark_lowest(entries, key):
    """Mark the lowest entry and record how far above it the others are (0.1 means 10%)."""
    priced = [e for e in entries if e and e[key] is not None]
    if len(priced) < 2:
        return
    lowest = min(priced, key=lambda e: e[key])
    lowest["lowest"] = True
    for entry in priced:
        entry["over"] = entry[key] / lowest[key] - 1 if lowest[key] else None


def compare_quotes(quotes, request_items, rates, today=None):
    results = [compare_quote(q, request_items, rates, today or date.today()) for q in quotes]
    for i in range(len(request_items)):
        mark_lowest([r["cells"][i] for r in results], "each")
    mark_lowest(results, "total")
    return results
