"""Score the AI on the sample quotes against the hand-typed answers. Needs GROQ_API_KEY."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv

from extract import extract_quote
from sample_data import ANSWERS, REQUEST

QUOTE_FIELDS = ["supplier_name", "quote_number", "quote_date", "valid_until", "currency", "freight_cost",
                "stated_total", "delivery_days"]
LINE_FIELDS = ["quantity", "pack_size", "unit_price", "line_total", "shelf_life"]


def score(expected, got):
    """Return (number correct, list of mistakes)."""
    pairs = [(f, getattr(expected, f), getattr(got, f)) for f in QUOTE_FIELDS]
    pairs.append(("number of lines", len(expected.lines), len(got.lines)))
    found = {line.request_item: line for line in got.lines}
    for line in expected.lines:
        other = found.get(line.request_item)
        pairs += [(f"item {line.request_item} {f}", getattr(line, f), getattr(other, f, "line missing")) for f in LINE_FIELDS]
    wrong = [f"{name}: expected {want!r}, got {have!r}" for name, want, have in pairs if want != have]
    return len(pairs) - len(wrong), wrong


if __name__ == "__main__":
    load_dotenv()
    folder = Path(__file__).parent / "samples"
    with ThreadPoolExecutor(max_workers=2) as pool:
        quotes = list(pool.map(lambda n: extract_quote((folder / n).read_bytes(), REQUEST), ANSWERS))
    right = total = 0
    for (name, expected), (got, warnings) in zip(ANSWERS.items(), quotes):
        ok, wrong = score(expected, got)
        right, total = right + ok, total + ok + len(wrong)
        print(f"{name}: {ok}/{ok + len(wrong)} fields correct")
        for mistake in wrong + warnings:
            print("   ", mistake)
    print(f"Overall: {right}/{total} ({right / total:.0%})")
