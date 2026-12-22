# Quote comparison

Upload supplier quotes as PDFs and see them side by side: price per piece, total for the full request,
delivery, payment terms, and a list of problems to raise with each supplier.

Built as a procurement demo. The sample suppliers and quotes are fictional.

![The comparison page, showing the hand-typed preview data](docs/preview.png)

## How it works

1. **Claude reads each PDF** (`extract.py`) and returns fixed fields, defined in `models.py`. If the quote
   doesn't state something, the field is empty. Each line keeps the original text so a person can check it.
2. **Plain Python compares the quotes** (`compare.py`). It converts pack sizes and currencies to a USD price
   per piece, re-adds the supplier's sums, and flags short quantities, expired quotes and missing details.
3. **A person decides.** The app marks the lowest price but doesn't choose a supplier.

AI is used only for reading, because quotes come in many layouts. The maths is ordinary code with tests.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python app.py    # http://localhost:5050
```

"Preview without AI" needs no API access. It uses details typed in by hand, not Claude's output.

## Put it online with Vercel

```bash
npx vercel login
npx vercel link
npx vercel env add ANTHROPIC_API_KEY production
npx vercel deploy --prod
```

Set a low monthly spend limit in the Claude Console first, and turn off automatic top-ups. The app limits file
size, pages and runs per visitor, but the spend limit is what caps the cost.

## Test it

```bash
pip install -r requirements-dev.txt
pytest                      # free, makes no API calls
python check_accuracy.py    # scores Claude on the 3 sample quotes, uses the paid API
```

## Limits

- Exchange rates are typed in by the user, not fetched.
- Three clean sample PDFs don't prove accuracy on real quotes. Test scans and long quotes before relying on it.
- Tax and import duty aren't compared.
- Quotes are sent to the Claude API. Get permission before uploading confidential documents.
- There is no login. It is a public demo, not a tool for real purchasing.

## Credit

Built by [ghost-mann](https://github.com/ghost-mann).
