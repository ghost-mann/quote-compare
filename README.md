# Quote comparison

Upload supplier quotes as PDFs and see them side by side: price per piece, total for the full request,
delivery, payment terms, and a list of problems to raise with each supplier.

**Try it:** https://quote-compare-pink.vercel.app

Built as a procurement demo. The sample suppliers and quotes are fictional.

![The comparison page, showing the hand-typed preview data](docs/preview.png)

## How it works

1. **AI reads each quote** (`extract.py`). The app takes the text out of the PDF, and an open model
   (gpt-oss-120b on Groq's free plan) returns the fixed fields defined in `models.py`. If the quote doesn't
   state something, the field is empty.
2. **The app checks the AI.** Each line must include the wording it came from. If that wording isn't in the
   PDF, the app flags the line.
3. **Plain Python compares the quotes** (`compare.py`). It converts pack sizes and currencies to a USD price
   per piece, re-adds the supplier's sums, and flags short quantities, expired quotes and missing details.
4. **A person decides.** The app marks the lowest price but doesn't choose a supplier.

AI is used only for reading, because quotes come in many layouts. The maths is ordinary code with tests.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
echo "GROQ_API_KEY=your_key" > .env   # get a key at https://console.groq.com/keys
python app.py                         # http://localhost:5050
```

"Preview without AI" needs no key. It uses details typed in by hand, not the AI's output.

## Put it online with Vercel

```bash
npx vercel login
npx vercel link
npx vercel env add GROQ_API_KEY production
npx vercel deploy --prod
```

## Test it

```bash
pip install -r requirements-dev.txt
pytest                      # makes no AI calls
python check_accuracy.py    # scores the AI on the 3 sample quotes
```

## Limits

- Exchange rates are typed in by the user, not fetched.
- Scanned PDFs don't work, because the app reads text rather than images.
- The free AI plan allows a limited number of requests each minute and day.
- Three clean sample PDFs don't prove accuracy on real quotes. Test it on many more before relying on it.
- Tax and import duty aren't compared.
- Quote text is sent to Groq. Get permission before uploading confidential documents.
- There is no login. It is a public demo, not a tool for real purchasing.

## Credit

Built by [ghost-mann](https://github.com/ghost-mann).
