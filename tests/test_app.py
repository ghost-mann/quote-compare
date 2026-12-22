import io
import json
import re
from datetime import date

import groq
import httpx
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


def test_prices_show_how_far_above_the_lowest_they_are():
    savanna, danube, lakeside = results()
    assert danube["cells"][0]["over"] == 0
    assert savanna["cells"][0]["over"] == pytest.approx(0.0659 / 0.0528 - 1, abs=0.001)
    assert savanna["total"] == pytest.approx(lakeside["total"] * (1 + savanna["over"]))
    assert danube["over"] is None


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


SAVANNA = (web.SAMPLES / "savanna.pdf").read_bytes()


def fake_groq(body, status=200):
    """A real SDK client whose network calls are answered locally."""
    sent = []

    def reply(request):
        sent.append(json.loads(request.content))
        return httpx.Response(status, json=body)

    client = groq.Groq(api_key="test", max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(reply)))
    return client, sent


def message(text):
    return {"id": "1", "object": "chat.completion", "created": 1, "model": extract.MODEL,
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}]}


def test_request_sends_text_and_schema_and_returns_a_quote():
    answer = ANSWERS["savanna.pdf"]
    client, sent = fake_groq(message(answer.model_dump_json()))
    assert extract.extract_quote(SAVANNA, REQUEST, client) == (answer, [])
    prompt = sent[0]["messages"][1]["content"]
    assert "2. Paracetamol 500 mg tablets - 50,000 tablets" in prompt and "57,500.00" in prompt
    assert sent[0]["response_format"]["json_schema"]["strict"] is True


def test_schema_follows_strict_mode_rules():
    schema = extract.Quote.model_json_schema()
    for part in [schema, *schema["$defs"].values()]:
        assert part["additionalProperties"] is False
        assert set(part["required"]) == set(part["properties"])


def test_every_expected_line_is_really_in_the_sample_pdfs():
    for name, answer in ANSWERS.items():
        assert extract.check_against_pdf(answer, extract.pdf_text((web.SAMPLES / name).read_bytes())) == []


def test_invented_lines_are_flagged():
    answer = ANSWERS["savanna.pdf"].model_copy(deep=True)
    answer.lines[0].source_text = "Surgical masks, box of 50"
    client, _ = fake_groq(message(answer.model_dump_json()))
    _, warnings = extract.extract_quote(SAVANNA, REQUEST, client)
    assert len(warnings) == 1 and "not found in the PDF" in warnings[0]


def test_doubtful_reading_is_read_again_and_the_better_one_kept():
    good, doubtful = ANSWERS["danube.pdf"], ANSWERS["danube.pdf"].model_copy(deep=True)
    doubtful.lines[0].pack_size = None
    replies = [doubtful, good]
    sent = []

    def reply(request):
        sent.append(json.loads(request.content)["reasoning_effort"])
        return httpx.Response(200, json=message(replies[len(sent) - 1].model_dump_json()))

    client = groq.Groq(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(reply)))
    danube = (web.SAMPLES / "danube.pdf").read_bytes()
    assert extract.extract_quote(danube, REQUEST, client) == (good, [])
    assert sent == ["low", "medium"]


@pytest.mark.parametrize("wording,size,ok", [
    ("carton (10 x 100 pcs)", 1000, True), ("10 boxes x 100", 1000, True), ("10 boxes x 100", 100, False), ("tin of 1,000", 1000, True),
    ("jar 500s", 500, True), ("tin of 1000", 100, False), ("each", 1, True),
])
def test_pack_size_must_appear_in_the_wording(wording, size, ok):
    line = ANSWERS["savanna.pdf"].lines[0].model_copy(
        update={"source_text": wording, "description": "Item", "pack_size": size})
    assert extract.pack_size_is_supported(line) is ok


def test_misread_pack_size_is_flagged():
    answer = ANSWERS["savanna.pdf"].model_copy(deep=True)
    answer.lines[1].pack_size = 100  # the quote says "tin of 1000"
    client, _ = fake_groq(message(answer.model_dump_json()))
    _, warnings = extract.extract_quote(SAVANNA, REQUEST, client)
    assert len(warnings) == 1 and "pack size of 100" in warnings[0]


@pytest.mark.parametrize("body,status,text", [
    (message(""), 200, "incomplete"),
    (message('{"supplier_name": "Cut'), 200, "incomplete"),
    ({"error": {"message": "no"}}, 401, "API key"),
    ({"error": {"message": "no"}}, 429, "free AI limit"),
    ({"error": {"message": "no"}}, 500, "error (500)"),
])
def test_bad_answers_become_clear_errors(body, status, text):
    client, _ = fake_groq(body, status)
    with pytest.raises(extract.ExtractionError, match=re.escape(text)):
        extract.extract_quote(SAVANNA, REQUEST, client)


def test_missing_key_scans_and_long_quotes_are_explained(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(extract.ExtractionError, match="No AI key"):
        extract.extract_quote(SAVANNA, REQUEST)
    with pytest.raises(extract.ExtractionError, match="no readable text"):
        extract.pdf_text(pdf().getvalue())
    monkeypatch.setattr(extract, "MAX_CHARS", 100)
    with pytest.raises(extract.ExtractionError, match="too long"):
        extract.pdf_text(SAVANNA)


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
    web.read_before.clear()
    return web.app.test_client()


FORM = {"items": "Gloves | 10,000 | pieces", "EUR": "1.1", "KES": "0.00775"}


def post(client, **form):
    return client.post("/compare", data={**FORM, **form}, content_type="multipart/form-data")


def test_preview_is_labelled_as_not_ai(client):
    page = post(client, source="preview").get_data(as_text=True)
    assert "The AI did not read the PDFs" in page and "Savanna Sample Medical Ltd" in page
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
        return ANSWERS["savanna.pdf"], ["Check this line by hand"]

    monkeypatch.setattr(web, "extract_quote", fake)
    files = [(pdf(), "good.pdf"), (pdf(title="unreadable"), "bad.pdf")]
    page = post(client, source="upload", quotes=files).get_data(as_text=True)
    assert "bad.pdf: could not be read" in page and "Check this line by hand" in page and "Savanna Sample Medical Ltd" in page


def test_text_from_a_quote_is_escaped(client, monkeypatch):
    quote = ANSWERS["savanna.pdf"].model_copy(update={"supplier_name": "<script>alert(1)</script>"})
    monkeypatch.setattr(web, "extract_quote", lambda data, items: (quote, []))
    page = post(client, source="upload", quotes=(pdf(), "x.pdf")).get_data(as_text=True)
    assert "<script>alert(1)" not in page


def test_large_uploads_and_repeat_runs_are_limited(client, monkeypatch):
    calls = []
    big = post(client, source="upload", quotes=(io.BytesIO(b"%PDF-" + b"0" * 5_000_000), "big.pdf"))
    assert big.status_code == 413 and "4 MB" in big.get_data(as_text=True)
    monkeypatch.setattr(web, "extract_quote", lambda data, items: calls.append(1) or (ANSWERS["savanna.pdf"], []))
    codes = [post(client, source="samples").status_code for _ in range(web.RUNS_PER_HOUR + 1)]
    assert codes == [200] * web.RUNS_PER_HOUR + [429]
    assert len(calls) == 3  # each sample is read once, then reused


def test_sample_pdfs_can_be_opened_but_other_files_cannot(client):
    assert client.get("/samples/danube.pdf").data.startswith(b"%PDF-")
    assert client.get("/samples/../app.py").status_code == 404


def test_score_reports_mistakes():
    good = ANSWERS["savanna.pdf"]
    assert score(good, good) == (24, [])
    correct, wrong = score(good, good.model_copy(update={"currency": "USD"}))
    assert correct == 23 and wrong == ["currency: expected 'KES', got 'USD'"]
