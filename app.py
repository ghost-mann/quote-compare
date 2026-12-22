"""Quote comparison web app. Run: python app.py, then open http://localhost:5050"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from flask import Flask, render_template, request

from compare import compare_quotes
from extract import ExtractionError, extract_quote
from sample_data import ANSWERS, RATES, REQUEST

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
MAX_FILES = 6
SAMPLES = Path(__file__).parent / "samples"


def parse_items(text):
    """One item per line: name | quantity | unit"""
    items = []
    for row in filter(None, (r.strip() for r in text.splitlines())):
        parts = [p.strip() for p in row.split("|")]
        try:
            name, quantity, unit = parts
            quantity = int(quantity.replace(",", ""))
        except ValueError:
            raise ValueError(f'Write each item as "name | quantity | unit". Check this line: {row}') from None
        if not name or quantity <= 0:
            raise ValueError(f"Each item needs a name and a quantity above 0. Check this line: {row}")
        items.append({"name": name, "quantity": quantity, "unit": unit})
    if not items:
        raise ValueError("Enter at least one item.")
    return items


def parse_rates(form):
    rates = {"USD": 1.0}
    for code in ("EUR", "KES"):
        value = form.get(code, "").strip()
        if value:
            try:
                rates[code] = float(value)
            except ValueError:
                raise ValueError(f"The {code} rate must be a number.") from None
            if not 0 < rates[code] < 1000:
                raise ValueError(f"The {code} rate must be above 0.")
    return rates


def page(status=200, **context):
    items = "\n".join(f"{i['name']} | {i['quantity']} | {i['unit']}" for i in REQUEST)
    context.setdefault("form", {"items": items, "EUR": RATES["EUR"], "KES": RATES["KES"]})
    return render_template("index.html", **context), status


@app.get("/")
def index():
    return page()


@app.post("/compare")
def compare():
    form = request.form
    try:
        items, rates = parse_items(form.get("items", "")), parse_rates(form)
        if form.get("source") == "preview":
            # The typed answers only match the sample request, so ignore edits to the item list.
            results = compare_quotes(list(ANSWERS.values()), REQUEST, rates)
            return page(form=form, results=results, items=REQUEST, preview=True)
        if form.get("source") == "samples":
            files = [(p.name, p.read_bytes()) for p in sorted(SAMPLES.glob("*.pdf"))]
        else:
            files = [(f.filename, f.read()) for f in request.files.getlist("quotes") if f.filename]
        if not files:
            raise ValueError("Choose at least one PDF quote.")
        if len(files) > MAX_FILES:
            raise ValueError(f"Compare up to {MAX_FILES} quotes at a time.")
        for name, data in files:
            if not data.startswith(b"%PDF-"):
                raise ValueError(f"{name} is not a PDF.")
    except ValueError as e:
        return page(400, form=form, errors=[str(e)])

    def read(file):
        try:
            return extract_quote(file[1], items), None
        except ExtractionError as e:
            return None, f"{file[0]}: {e}"

    with ThreadPoolExecutor(max_workers=3) as pool:
        outcomes = list(pool.map(read, files))
    quotes = [q for q, _ in outcomes if q]
    errors = [e for _, e in outcomes if e]
    results = compare_quotes(quotes, items, rates) if quotes else None
    return page(200 if quotes else 502, form=form, results=results, items=items, errors=errors)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050)
