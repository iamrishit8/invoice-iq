# InvoiceIQ

Upload a GST invoice (PDF or photo). A language model extracts its fields into Postgres, Python checks the arithmetic, and you ask questions about your purchases in a streaming chat that uses tool calling.

**Live:** https://invoiceiq-gamma.vercel.app

It runs on free models only, so **use public or made-up invoices only**: free model hosts may keep what they receive.

![Landing page](docs/img/landing.png)

## Try it

No sign-up. The upload page has five made-up sample invoices whose results are saved, and the chat page has suggested questions with saved answers. Neither asks a model.

Uploading your own file or typing your own question does, and everyone shares one quota of 50 requests a day:

| A day, from 05:30 IST | Uploads | Typed questions |
|---|---|---|
| One browser | 3 | 5 |
| One network address | 10 | 20 |

A browser sees only its own uploads and the samples. It is identified by a random ID that it stores, not by an account. You can delete an upload, and the app deletes it after 24 hours anyway. That covers the app's own database: it cannot delete anything a model host kept.

| A wrong total is flagged | A saved answer, with the tool that ran |
|---|---|
| ![Upload result, flagged for review](docs/img/upload-result.png) | ![Chat page](docs/img/chat.png) |

## Accuracy

**25 of 30 test invoices (83.3%) were fully correct.** One wrong field makes the whole invoice wrong. Measured on 30 Dec 2026 with prompt `extract-2` on `particle-1` (free), with no backup models. The prompt was tuned on 10 other invoices and not changed during the test.

| Invoice type | Fully correct |
|---|---|
| Digital PDF (generated) | 10/10 |
| Made-up scan or photo | 9/10 |
| Real pharmacy invoice | 6/10 |

| Field | Correct |
|---|---|
| Vendor, date, currency, total | 30/30 each |
| Invoice number, subtotal | 29/30 each |
| Other charges, line items | 28/30 each |
| Tax | 27/30 |

| Per invoice | |
|---|---|
| Latency | median 4.2 s, 95th percentile 7.9 s |
| Tokens | 964 in, 238 out on average |
| Cost charged | $0 |
| List price of the paid version of the model | $0.000187 |

The model's host often answered "429, too busy". Those invoices were asked again later, because no answer had been given. An unreadable reply would have counted as wrong, and there were none. Latency is for the attempt that answered, not the waiting.

### Where it failed

| Invoice | What went wrong | Flagged for review? |
|---|---|---|
| `test-scan-05` | Tax ₹1 short of the two printed tax lines added together | No: a ₹1 gap is within tolerance |
| `test-real-01` | Tax ₹259.00 instead of ₹258.72, which is total minus subtotal | No: the sum works |
| `test-real-02` | Tax ₹37.24 instead of ₹37.54, which is total minus subtotal | No: the sum works |
| `test-real-06` | A discount already inside the subtotal was subtracted again; line amounts taken from before the discount. The page header is also cut off | Yes |
| `test-real-08` | Faint print: one digit of the invoice number, one of two tax-rate subtotals missed, a deduction added, items misread | Yes |

**The arithmetic check caught 2 of the 5 wrong invoices, and flagged none of the 25 correct ones.** It only proves that the numbers in one reply agree with each other. In two misses the tax appears to have been worked out from the total, so the sum could not fail. The likely fix is to read CGST, SGST and IGST separately and add them in Python. That is not built or measured.

Rebuild these numbers from the saved replies, without any model call:

```bash
cd backend && uv run python -m evals.fetch_data && uv run python -m evals.run test --report --details
```

## How it works

```mermaid
flowchart LR
    B[Browser: Next.js + useChat] -->|upload, correct, ask| A[FastAPI]
    A -->|SSE stream| B
    A --> P[(Postgres)]
    A -->|one client, free models| O[OpenRouter]
```

- **Extraction:** text is read from digital PDFs locally; scans and photos are sent as images. The reply must validate against a Pydantic schema.
- **Checks in code:** subtotal + tax + other charges must equal the total within ₹1. A mismatch or a likely duplicate goes to a person, and the model is not asked again.
- **Chat:** the model picks one of three fixed, read-only queries. It never writes SQL.
- **Quota:** uploading the same file twice costs no model call, every attempt is logged with tokens and latency, and the app has its own daily limit.

More in [architecture.md](architecture.md) (how) and [decision.md](decision.md) (why).

## Run it locally

You need Docker, [uv](https://docs.astral.sh/uv/), pnpm and an [OpenRouter](https://openrouter.ai) API key.

```bash
docker compose up -d db
cp backend/.env.example backend/.env    # add your key
cd backend && uv run python -m app.migrate && uv run fastapi dev app/main.py
```

In a second terminal:

```bash
cd frontend && pnpm install && pnpm dev    # http://localhost:3000
```

Try it locally with the made-up invoices in [data/samples/](data/samples/). The last one has a wrong total on purpose.

## Tests and evaluation

```bash
cd backend && uv run pytest                                # mocked model, needs the local Postgres
cd frontend && pnpm test && pnpm typecheck && pnpm lint
cd backend && uv run python -m evals.fetch_data            # download the 40 invoices
cd backend && uv run python -m evals.run test --report     # rebuild the report, no model calls
```

Prompts were tuned on 10 invoices and tested on 30 others. One wrong field makes the whole invoice wrong. Line item descriptions are not scored.

## Deploying

1. **Neon:** create a database. Use the direct connection string (not the pooled one) as `DATABASE_URL`. `DATABASE_READONLY_URL` is the same address with the user `invoiceiq_reader` and a long password that you choose.
2. **Render:** create a Blueprint from this repo ([render.yaml](render.yaml)) and fill in the values it asks for. Migrations run when the service starts.
3. **Vercel:** import the repo with `frontend` as the root directory, and set `NEXT_PUBLIC_API_URL` to the Render address.
4. Set `FRONTEND_ORIGIN` on Render to the Vercel address, without a trailing slash.

## Known limits

- The digital PDFs in the test set are generated by this project, so they are easier than real ones.
- The real invoices all went to one chemist in Surat, so they say little about other kinds of business.
- With 30 test invoices, one invoice moves the result by 3.3 points.
- A wrong tax amount can pass the arithmetic check. Passing it does not mean the values match the paper.
- Only the default model has read an image successfully. If it is down, scans and photos may fail.
- 50 model requests a day, shared by everyone using the app.
- No user accounts: clearing the browser's storage loses access to your uploads, and anyone who has your browser's ID can read them. No GSTIN, HSN or CGST/SGST/IGST split.
- The defences against instructions hidden in invoices limit what they can do. They do not guarantee the model ignores them.
- On Render's free tier the server sleeps after 15 idle minutes and takes about a minute to wake.

## Data

Both datasets are licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Invoice images are downloaded by script and not stored here.

- [Divya52/indian-gst-invoices](https://huggingface.co/datasets/Divya52/indian-gst-invoices): made-up GST invoices.
- [rajdeepsingh67/indian-pharmacy-invoices](https://huggingface.co/datasets/rajdeepsingh67/indian-pharmacy-invoices), built on the "Medical Bills Dataset" by dhruvasingh and the Roboflow project "docparse": real invoices. Their labels were written for this project from the images, without using the model under test, and the 10 test labels were checked by hand.
