"""Quote comparison web app. Run: python app.py, then open http://localhost:5050"""
import hashlib
import io
import time
from collections import OrderedDict, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, render_template, request, send_from_directory
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from compare import compare_quotes
from extract import ExtractionError, extract_quote
from sample_data import ANSWERS, RATES, REQUEST

load_dotenv()
app = Flask(__name__)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 3600  # let browsers keep the font, logo and styles
# Limits for a public demo: they keep each request small and cheap.
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024  # Vercel rejects bodies over 4.5 MB
MAX_FILES = 3
MAX_PAGES = 10
MAX_ITEMS = 20
RUNS_PER_HOUR = 10
recent_runs = defaultdict(deque)
read_before = OrderedDict()  # AI results for identical PDFs and items, to save the free allowance
SAMPLES = Path(__file__).parent / "samples"


def too_many_runs(visitor):
    """Slow down repeat use. Counts reset when the server restarts, so the API spend limit is the real cap."""
    now, runs = time.time(), recent_runs[visitor]
    while runs and now - runs[0] > 3600:
        runs.popleft()
    if len(runs) >= RUNS_PER_HOUR:
        return True
    runs.append(now)
    return False


def read_quote(data, items):
    key = hashlib.sha256(data + repr(items).encode()).hexdigest()
    if key not in read_before:
        read_before[key] = extract_quote(data, items)
        if len(read_before) > 50:
            read_before.popitem(last=False)
    return read_before[key]


def check_pdf(name, data):
    if not data.startswith(b"%PDF-"):
        raise ValueError(f"{name} is not a PDF.")
    try:
        pages = len(PdfReader(io.BytesIO(data)).pages)
    except (PyPdfError, ValueError, KeyError, TypeError, RecursionError):
        raise ValueError(f"{name} could not be opened. It may be damaged or password protected.") from None
    if pages > MAX_PAGES:
        raise ValueError(f"{name} has {pages} pages. The limit is {MAX_PAGES}.")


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
    if len(items) > MAX_ITEMS or len(text) > 4000:
        raise ValueError(f"Enter up to {MAX_ITEMS} short items.")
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


@app.get("/samples/<name>")
def sample(name):
    return send_from_directory(SAMPLES, name)


@app.errorhandler(413)
def too_large(_):
    return page(413, errors=["Those files are too large. The limit is 4 MB in total."])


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
            check_pdf(name, data)
    except ValueError as e:
        return page(400, form=form, errors=[str(e)])
    if too_many_runs(request.headers.get("X-Forwarded-For", request.remote_addr)):
        return page(429, form=form, errors=[f"This demo allows {RUNS_PER_HOUR} runs an hour. Try again later."])

    def read(file):
        try:
            return read_quote(file[1], items), None
        except ExtractionError as e:
            return None, f"{file[0]}: {e}"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(read, files))
    read_ok = [r for r, _ in outcomes if r]
    errors = [e for _, e in outcomes if e]
    results = compare_quotes([quote for quote, _ in read_ok], items, rates) if read_ok else None
    for result, (_, warnings) in zip(results or [], read_ok):
        result["flags"] = warnings + result["flags"]
    return page(200 if read_ok else 502, form=form, results=results, items=items, errors=errors)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050)
