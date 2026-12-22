import io
import json
from datetime import date

import anthropic
import httpx2
import pytest
from pypdf import PdfWriter

import app as web
import extract
from check_accuracy import score
from compare import compare_quotes
from sample_data import ANSWERS, RATES, REQUEST

TODAY = date(2026, 12, 22)


def results(**changes):
    quotes = [q.model_copy(deep=True) for q in ANSWERS.values()]
    for field, value in changes.items():
        setattr(quotes[0], field, value)
    return compare_quotes(quotes, REQUEST, RATES, TODAY)


def test_prices_are_compared_per_piece_across_pack_sizes_and_currencies():
    savanna, danube, lakeside = results()
    assert savanna["cells"][0]["each"] == pytest.approx(850 / 100 * 0.00775)
    assert danube["cells"][0]["each"] == pytest.approx(48 / 1000 * 1.10)
    assert lakeside["cells"][0]["each"] == pytest.approx(0.059)
    assert [r["cells"][0]["lowest"] for r in (savanna, danube, lakeside)] == [False, True, False]


def test_total_uses_requested_quantity_and_skips_incomplete_quotes():
    savanna, danube, lakeside = results()
    assert savanna["total"] == pytest.approx(212500 * 0.00775)
    assert danube["total"] is None
    assert lakeside["total"] == pytest.approx(590 + 405 + 475)  # 50,000 tablets, not the 40,000 offered
    assert lakeside["lowest"] and not savanna["lowest"]


def test_freight_is_added_in_usd():
    assert results(freight_cost=1000)[0]["total"] == pytest.approx(213500 * 0.00775)


def test_problems_planted_in_the_samples_are_flagged():
    savanna, danube, lakeside = results()
    assert savanna["flags"] == []
    assert "Quote expired on 2026-11-30" in danube["flags"]
    assert "Oral rehydration salts, 1 litre: not quoted" in danube["flags"]
    assert lakeside["flags"] == [
        "Nitrile examination gloves, medium: shelf life is not stated",
        "Paracetamol 500 mg tablets: only 40,000 of 50,000 tablets offered",
        "Grand total is 1,489.00, but the lines add up to 1,389.00",
        "Delivery time is not stated",
        "No quality certificates mentioned",
    ]


@pytest.mark.parametrize("field,value,flag", [
    ("currency", None, "Currency is not stated"),
    ("currency", "GBP", "No exchange rate entered for GBP"),
    ("valid_until", "soon", "Validity date could not be read: soon"),
    ("freight_cost", None, "Freight cost is not stated"),
    ("stated_total", None, "Grand total is not stated"),
])
def test_missing_details_are_flagged_not_guessed(field, value, flag):
    first = results(**{field: value})[0]
    assert flag in first["flags"]
    if field == "currency":
        assert first["total"] is None


def test_unknown_pack_size_is_not_compared():
    quotes = [ANSWERS["savanna.pdf"].model_copy(deep=True)]
    quotes[0].lines[0].pack_size = None
    first = compare_quotes(quotes, REQUEST, RATES, TODAY)[0]
    assert first["cells"][0]["each"] is None and first["total"] is None


def fake_claude(body, status=200):
    """A real SDK client whose network calls are answered locally."""
    sent = []

    def reply(request):
        sent.append(json.loads(request.content))
        return httpx2.Response(status, json=body)

    client = anthropic.Anthropic(api_key="test", max_retries=0,
                                 http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(reply)))
    return client, sent


def message(text, stop="end_turn"):
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": extract.MODEL, "stop_reason": stop,
            "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
            "content": [{"type": "text", "text": text}] if text else []}


def test_request_sends_pdf_and_schema_and_returns_a_quote():
    answer = ANSWERS["savanna.pdf"]
    client, sent = fake_claude(message(answer.model_dump_json()))
    assert extract.extract_quote(b"%PDF-test", REQUEST, client) == answer
    body = sent[0]
    assert body["model"] == "claude-haiku-5-5"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["output_config"]["effort"] == "medium"
    assert body["messages"][0]["content"][0]["source"]["media_type"] == "application/pdf"
    assert "2. Paracetamol 500 mg tablets - 50,000 tablets" in body["messages"][0]["content"][1]["text"]


@pytest.mark.parametrize("body,status", [
    (message("", "refusal"), 200),
    (message("", "schema_enforcement_failed"), 200),
    (message('{"supplier_name": "Cut', "max_tokens"), 200),
    ({"type": "error", "error": {"type": "authentication_error", "message": "no"}}, 401),
    ({"type": "error", "error": {"type": "rate_limit_error", "message": "no"}}, 429),
    ({"type": "error", "error": {"type": "api_error", "message": "no"}}, 500),
])
def test_bad_answers_become_clear_errors(body, status):
    client, _ = fake_claude(body, status)
    with pytest.raises(extract.ExtractionError):
        extract.extract_quote(b"%PDF-test", REQUEST, client)


def pdf(pages=1, title="x"):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(100, 100)
    writer.add_metadata({"/Title": title})
    out = io.BytesIO()
    writer.write(out)
    return io.BytesIO(out.getvalue())


@pytest.fixture
def client():
    web.recent_runs.clear()
    return web.app.test_client()


FORM = {"items": "Gloves | 10,000 | pieces", "EUR": "1.1", "KES": "0.00775"}


def post(client, **form):
    return client.post("/compare", data={**FORM, **form}, content_type="multipart/form-data")


def test_preview_is_labelled_as_not_ai(client):
    page = post(client, source="preview").get_data(as_text=True)
    assert "Claude did not read the PDFs" in page and "Savanna Sample Medical Ltd" in page
    assert "Oral rehydration salts, 1 litre" in page  # edited item lists don't relabel the sample prices


@pytest.mark.parametrize("form,text", [
    ({"items": "gloves"}, "Check this line: gloves"),
    ({"items": ""}, "at least one item"),
    ({"KES": "abc"}, "KES rate must be a number"),
    ({"KES": "nan"}, "KES rate must be above 0"),
    ({}, "Choose at least one PDF"),
    ({"quotes": (io.BytesIO(b"hello"), "notes.pdf")}, "notes.pdf is not a PDF"),
    ({"quotes": (io.BytesIO(b"%PDF-1.4 broken"), "bad.pdf")}, "bad.pdf could not be opened"),
    ({"quotes": (pdf(11), "long.pdf")}, "long.pdf has 11 pages"),
    ({"quotes": [(pdf(), f"{n}.pdf") for n in range(4)]}, "up to 3 quotes"),
])
def test_bad_input_is_explained(client, form, text):
    response = post(client, source="upload", **form)
    assert response.status_code == 400 and text in response.get_data(as_text=True)


def test_one_unreadable_quote_does_not_lose_the_others(client, monkeypatch):
    def fake(data, items):
        if b"unreadable" in data:
            raise extract.ExtractionError("could not be read")
        return ANSWERS["savanna.pdf"]

    monkeypatch.setattr(web, "extract_quote", fake)
    files = [(pdf(), "good.pdf"), (pdf(title="unreadable"), "bad.pdf")]
    page = post(client, source="upload", quotes=files).get_data(as_text=True)
    assert "bad.pdf: could not be read" in page and "Savanna Sample Medical Ltd" in page


def test_text_from_a_quote_is_escaped(client, monkeypatch):
    quote = ANSWERS["savanna.pdf"].model_copy(update={"supplier_name": "<script>alert(1)</script>"})
    monkeypatch.setattr(web, "extract_quote", lambda data, items: quote)
    page = post(client, source="upload", quotes=(pdf(), "x.pdf")).get_data(as_text=True)
    assert "<script>alert(1)" not in page


def test_large_uploads_and_repeat_runs_are_limited(client, monkeypatch):
    big = post(client, source="upload", quotes=(io.BytesIO(b"%PDF-" + b"0" * 5_000_000), "big.pdf"))
    assert big.status_code == 413 and "4 MB" in big.get_data(as_text=True)
    monkeypatch.setattr(web, "extract_quote", lambda data, items: ANSWERS["savanna.pdf"])
    codes = [post(client, source="samples").status_code for _ in range(web.RUNS_PER_HOUR + 1)]
    assert codes == [200] * web.RUNS_PER_HOUR + [429]


def test_sample_pdfs_can_be_opened_but_other_files_cannot(client):
    assert client.get("/samples/danube.pdf").data.startswith(b"%PDF-")
    assert client.get("/samples/../app.py").status_code == 404


def test_score_reports_mistakes():
    good = ANSWERS["savanna.pdf"]
    assert score(good, good) == (24, [])
    correct, wrong = score(good, good.model_copy(update={"currency": "USD"}))
    assert correct == 23 and wrong == ["currency: expected 'KES', got 'USD'"]
