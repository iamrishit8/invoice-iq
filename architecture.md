# InvoiceIQ: architecture

This is the design doc, first written before the code. **Status: built and deployed.** The frontend is at https://invoiceiq-gamma.vercel.app (Vercel), the API at https://invoiceiq-api-oaqp.onrender.com (Render) and the database on Neon. Update it in the same commit as any change that makes it wrong.

## Overview

```mermaid
flowchart LR
    B[Browser: Next.js + useChat] -->|upload, list, correct| A[FastAPI]
    B -->|question| A
    A -->|SSE stream| B
    A --> P[(Postgres)]
    A -->|llm.py only| O[OpenRouter]
```

FastAPI owns all logic, the database and the OpenRouter key. The frontend only displays things. The browser calls FastAPI directly, and CORS allows only the frontend's address (`FRONTEND_ORIGIN`). No sign-in or code is needed.

**Owner mode** is optional. A request with the right `X-Access-Code` has no visitor or address limit and sees the whole call log. It does not lift OpenRouter's cap or `DAILY_REQUEST_LIMIT`, and it shows no one else's invoices: the owner's data is still tied to their own visitor ID. A wrong code is a 401, never a silent fall back. After 5 wrong codes from one address in 15 minutes, any code from it is a 429 until the oldest guess ages out; the count is in memory, so a restart clears it. With `ACCESS_CODE` empty there is no owner mode. The frontend offers it through a footer link and keeps the code in local storage.

## Who sees what

The browser makes a random UUID once (`crypto.randomUUID`), keeps it in local storage and sends it as `X-Visitor-Id`. Every request except `/health` needs a valid one; only the owner may leave it out, and then sees the demo rows and cannot upload. An upload is saved with that ID, and a visitor sees their own rows and the demo rows (`is_demo`), nothing else. A row with no visitor that is not a demo (saved before visitors existed) is hidden from everyone and never deleted.

| Path to a row | How it is filtered |
|---|---|
| List, get, correct, duplicate check, file-hash lookup | `VISIBLE` in `invoices.py`, part of the query. Another visitor's invoice is a 404 |
| Chat tools | The same condition in every query, and row-level security for `invoiceiq_reader` |
| Call log | `llm_calls.visitor_id` matches the caller. The owner sees all of it |

For the chat tools, `run_tool` sets `app.visitor_id` for the length of one transaction, and the policies on `invoices` and `line_items` read it. The model never chooses it. The app's own database user owns the tables, so row-level security does not apply to it: its queries must filter.

A visitor ID is a secret the browser holds, not an account. Clearing the browser's storage loses access to the uploads.

## Limits and clean-up

A day starts at 00:00 UTC. Only actions that are about to call a model are counted, so repeat uploads, samples and rejected files are free.

| Limit a day | Uploads | Questions |
|---|---|---|
| One visitor ID | 3 | 5 |
| One network address | 10 | 20 |

The numbers are settings (`VISITOR_DAILY_UPLOADS` and the three like it). `usage_events` holds one row per use, apart from `invoices`, so deleting an upload does not give it back. A transaction-wide advisory lock makes the count and the insert one step, so requests arriving together cannot pass the limit. A use is not given back if the model then fails.

**The shared quota.** The 50 daily requests belong to the OpenRouter account, so the local count cannot see what a development machine or an accuracy run used. Before a visitor's model call, the app asks OpenRouter's key endpoint (through `llm.py`, answer kept for 5 seconds) and refuses, without charging the visitor, when 10 or fewer remain (`QUOTA_RESERVE`). The owner skips this. If the endpoint cannot be read, `DAILY_REQUEST_LIMIT` is the only guard. Samples and repeat uploads never ask.

The address comes from `CF-Connecting-IP`, which Render's Cloudflare edge sets; a request that brings its own is refused there ([Render's article](https://render.com/articles/host-pocketbase-on-render)). `X-Forwarded-For` is never read, because its first entry is whatever the caller sent. Only an HMAC of the address is stored (of the /64 for IPv6), and the rows are deleted after 48 hours.

`DELETE /invoices/{id}` removes the visitor's own upload. All uploads with a visitor are deleted 24 hours after they were made, by a task that runs at startup and then hourly. Demo rows and rows from before visitors are not touched. A deleted invoice leaves its `llm_calls` rows, with `invoice_id` set to null.

## Demo invoices

The five made-up PDFs in `data/samples/` were each extracted once by `evals/make_demo.py`, on the default model, and the results are committed in `backend/app/demo/`. The migrate step inserts the ones that are missing, with no model call. They are filed under the all-zero visitor ID, which the API refuses from a browser, and marked `is_demo`: everyone sees them and `PATCH` is refused with a 403.

The same PDFs are served from `frontend/public/samples/`. Uploading one matches the demo row by its hash, so it costs no request, and the UI says the result was saved. A test checks that the three copies (sample, served file, saved hash) agree.

### Saved answers

The chat page offers suggested questions whose answers were recorded from real runs over the demo invoices, by `evals/record_answers.py`, and are committed in `frontend/src/lib/saved-answers.json`. Clicking one adds the question and the saved answer to the conversation, with the tools that ran and a "Saved answer" label. Nothing is sent, so it works with no quota and with the API asleep. A test reruns each recorded tool call on the demo invoices and fails if the figures have changed.

## Folders

```
backend/
  app/
    main.py          app setup, CORS, caller identification, routes
    config.py        settings from environment variables
    access.py        visitor ID and owner code
    limits.py        daily request guard, body size limit
    usage.py         daily limits per visitor and per address
    cleanup.py       deletes uploads after 24 hours
    db.py            connection pool and call log
    migrate.py       applies new .sql files, recorded in schema_migrations
    seed.py          loads the demo invoices from demo/, called by migrate.py
    demo/            saved extraction results for the samples
    schemas.py       Pydantic models
    ingest.py        file checks, hashing, PDF text, image shrinking
    llm.py           the only file that talks to OpenRouter
    extract.py       extraction prompt and call
    invoices.py      upload flow, saving, reading, correcting
    checks.py        total check, duplicate check
    tools.py         chat tools and their SQL
    calls.py         reading the call log
    chat.py          tool loop
    stream.py        SSE events in the AI SDK's format
  migrations/        numbered .sql files
  tests/
  evals/             dataset script, runner, scorer and saved results
frontend/src/        Next.js app
  app/               pages
  components/        shared pieces of UI
  lib/               API calls and small functions, with their tests
data/
  samples/           made-up invoices for the demo, drawn by evals/make_samples.py, committed
  labels/            correct values and dataset versions, committed
  downloads/         invoice files fetched by script, never committed
```

## Uploading an invoice

1. Check the file's real type (PDF, JPEG or PNG), its size (10 MB) and its page count (5).
2. Hash the bytes with SHA-256. If this visitor can already see that hash, return that invoice. **No LLM call.**
3. If the PDF contains usable text, extract it locally. Otherwise render the pages as images and shrink them.
4. Send the text or images to the LLM with a JSON schema.
5. Validate the reply with Pydantic.
6. Run the checks in code.
7. Save the invoice and its line items in one transaction, as `ok` or `needs_review`.

If the reply fails validation, the next model gets a try, within the 3-request limit. A failed total check is **not** repeated: it goes to a person, because asking again costs a request and invites the model to invent a number that adds up.

## Asking a question

1. The browser sends the conversation. The backend keeps the text of the last 6 messages, up to 2,000 characters each, starting from a user message.
2. The LLM either answers or asks for a tool.
3. Our code validates the arguments, runs a fixed query and returns the rows as JSON.
4. The LLM writes the answer, which streams to the browser.
5. The loop ends after 4 LLM calls, even if the model wants more. Failed attempts count. The fourth call is sent with `tool_choice: none`, so it has to answer.

Text is passed on as it arrives. A model that fails before sending any text is replaced by the next one; after that the answer fails. A call the browser abandons is logged as `cancelled`.

| Tool | Arguments | Returns |
|---|---|---|
| `sum_spend` | vendor, date range, group by vendor or month (all optional) | Totals per currency, invoice count, how many need review |
| `list_invoices` | vendor, date range, status, limit (20 at most) | One short row per invoice |
| `get_invoice` | invoice id | The full invoice with line items |

The tools connect as `invoiceiq_reader`, which can select from `invoices` and `line_items` and nothing else. A migration creates the role; `migrate.py` sets its password from `DATABASE_READONLY_URL`. A date filter skips invoices with no date, so `sum_spend` also returns how many it skipped. Invalid arguments are answered with an `error` result, not an exception.

Vendor matching ignores case and accepts part of a name. Every result includes the vendor names that matched, so the answer can say which "Acme" it counted.

### Stream format

`POST /chat` takes `{"messages": [...]}` as `useChat` sends it. Only the text parts are used, and only `user` and `assistant` roles are accepted. A failure after the response has started is sent as an `error` event, followed by `[DONE]`.

The response has the header `x-vercel-ai-ui-message-stream: v1`. Each event is `data: {json}` followed by a blank line:

`start` → `start-step` → `tool-input-available` → `tool-output-available` → `finish-step` → `start-step` → `text-start` → `text-delta` (many) → `text-end` → `finish-step` → `finish` → `[DONE]`

Reference: https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol

## Data

**invoices**

| Column | Type | Notes |
|---|---|---|
| id | uuid | primary key |
| visitor_id | uuid | who uploaded it. Null only on rows from before visitors |
| is_demo | boolean | visible to everyone |
| file_sha256 | text | unique per visitor, prevents paying twice for one file |
| vendor, invoice_number | text | |
| invoice_date | date | |
| currency | char(3) | usually `INR` |
| subtotal, tax, other_charges, total | numeric(14,2) | |
| status | text | `ok`, `needs_review` or `reviewed` |
| review_reasons | text[] | for example `total_mismatch`, `possible_duplicate` |
| source_kind | text | `pdf_text` or `image` |
| created_at | timestamptz | |

**line_items:** id, invoice_id (deleted with the invoice), position, description, quantity, unit_price, amount

**llm_calls:** id, created_at, visitor_id, purpose (`extract`, `chat` or `eval`), invoice_id, model, prompt_version, input_tokens, output_tokens, cached_tokens, cost_usd, list_price_usd, latency_ms, status, error. It never stores prompt or invoice text.

Field meanings:
- **subtotal** is the taxable value after discounts.
- **tax** is all GST added together.
- **other_charges** is everything else, such as freight and rounding. It can be negative. If the invoice doesn't print it, it is null and counts as zero in the total check.
- **A line item's amount** is its taxable value (after discount, before GST) where the row prints one, otherwise the amount the row prints. **Unit price** is the rate before tax and before discount.
- Any other missing field is stored as null and flagged. It is never guessed.

## Frontend

| Page | What it does |
|---|---|
| `/` | Landing page, built ahead of time, so it shows while the API sleeps: how it works, the measured accuracy (copied from the README) and the known limits |
| `/upload` | Uploads a file or a sample and shows the extracted fields and review flags |
| `/invoices` | Lists invoices, filtered by status |
| `/invoices/[id]` | Shows one invoice with a correction form that sends only the changed fields |
| `/chat` | `useChat` reading the stream from `POST /chat`, showing each tool's arguments and result. Answers are plain text. Suggested questions replay saved answers. The page scrolls to follow a new answer only when the reader is already near its end (`lib/follow.ts`) |
| `/calls` | The last 100 rows of `llm_calls` and the free requests left today |

The look is dark only: design tokens in `app/globals.css`, fonts served from the app itself by `next/font`, and drawings made as inline SVG from one isometric projection (`lib/iso.ts`). Their animations are CSS and do not run when the system asks for reduced motion. On a narrow screen each table row becomes a labelled block (`stack-table`).

Every page pings `/health` once on load. If that takes over 3 seconds, a banner says the server is waking up.

Money and quantities stay strings from the API to the screen and back, so JavaScript never holds them as floats. `GET /calls` asks OpenRouter's key endpoint for the quota through `llm.py`. That is not a model request.

## LLM calls

### Models

Free models only, set in `backend/.env`. The code contains no model names.

```bash
LLM_DEFAULT_MODEL=particle-ai/particle-1:free
LLM_BACKUP_MODELS=nvidia/nemotron-3.5-super-vl:free,google/gemma-4-31b-it:free,google/gemma-4-26b-a4b-it:free,z-ai/glm-5.3:free,prime-intellect/intellect-4:free
```

| Order | Model | Listed as reading images | Strict JSON schema | Real calls on 29 Dec 2026 |
|---|---|---|---|---|
| Default | `particle-ai/particle-1:free` | Yes | Yes | Image to JSON and tool call both worked |
| Backup 1 | `nvidia/nemotron-3.5-super-vl:free` | Yes | Yes | Tool call worked. Every image request got a 503 |
| Backup 2 | `google/gemma-4-31b-it:free` | Yes | No | 429 from the host |
| Backup 3 | `google/gemma-4-26b-a4b-it:free` | Yes | No | 429 from the host |
| Backup 4 | `z-ai/glm-5.3:free` | No | Yes | 429 from the host |
| Backup 5 | `prime-intellect/intellect-4:free` | No | Yes | 429 from the host |

Only two of the six have answered so far, and **only the default has read an image.** If it is down, uploads of scans and photos may fail. The order of the backups is therefore a guess, not a result.

On 31 Dec 2026 each of the four other free models that can read images got one request with a picture of a sample invoice (`uv run python -m evals.image_check <model> ...`). `nemotron-3.5-super-vl` and `nemotron-3-nano-omni` returned 503, and both `gemma-4` models returned 429. None read the image.

- **Free only:** the app refuses to start if any model name doesn't end in `:free`.
- **What each model can do** is read from OpenRouter's public model list at startup, which isn't an LLM request. Images skip text-only models, and chat skips models without tool support. Models without strict schemas get the schema in the prompt. Pydantic checks every reply either way.
- **Reasoning** is switched off. `glm-5.3` and `intellect-4` don't allow that, so they get the lowest setting and a larger output cap.
- **Resting a failed model:** after a failure, a model is skipped for 10 minutes, so the next request doesn't waste an attempt on it.

### Privacy

Free hosts may keep or train on what they receive. InvoiceIQ therefore handles public and made-up invoices only, and the upload page says not to upload confidential ones. Using it for private invoices would need different models.

### Saving requests and tokens

| Technique | What it saves |
|---|---|
| File hash lookup before any call | The whole request, on repeat uploads |
| Local PDF text in place of page images | Image tokens, and text-only backups can help |
| Totals and checks done in SQL and Python | Extra calls and output tokens |
| Reasoning off, output length capped | Output tokens |
| Short prompt, no examples unless tuning proves they help | Input tokens |
| Fixed text first, changing text last | Input cost, where the provider supports prompt caching |
| Last 6 messages, 20 rows per tool | Input tokens in chat |
| Mocked model in tests, cached results in evals | Development requests |

We log `cached_tokens` to see whether prompt caching works on the free models. We don't assume it does.

### When a call fails

A retry goes to the next model in the list, not back to the one that just failed.

| Failure | Response |
|---|---|
| Model busy (429 from its host), timeout or 5xx | Next model |
| Every attempt so far found a busy host (429 or 503) | Wait 5 seconds and ask the first model once more, in place of the last attempt. If that fails too, the message suggests a sample |
| Reply fails validation, or is cut off | Next model. A partial invoice is never saved |
| Our per-minute limit (429) | Wait as long as the header says, then try again |
| Our daily limit (429) | Stop at once and say when it resets. Backups share the same quota |
| Failure after a chat answer has started streaming | Show an error. Switching models mid-sentence would garble the answer |

Before each attempt, the app counts the day's `extract` and `chat` rows in `llm_calls` that reached a model, and stops at `DAILY_REQUEST_LIMIT` with a message saying when it resets. Requests arriving together can overshoot by a few. A request whose `Content-Length` is over about 10 MB gets a 413 before its body is read. A chunked request has no length, so its bytes are counted as they arrive and reading stops at the same size.

An upload makes 3 requests at most and a chat question 4, counting every attempt. On 29 Dec 2026, failed attempts (429 and 503) did not count against the daily quota. The OpenAI SDK's automatic retries are switched off, because they would spend quota without being logged.

### Cost

The free models cost $0. A README that says only "$0" tells the reader little, so each call also records `list_price_usd`: what the same tokens would cost on the paid version. The README shows both, clearly labelled.

## Running it in production

`backend/Dockerfile` builds the API image. It runs as a non-root user, applies any new migrations and then starts uvicorn on `$PORT`. `render.yaml` describes the Render service; secrets and model names are typed into Render's dashboard.

The hosted database suspends when idle and drops its connections, while the API may stay awake. Both connection pools therefore check a connection before handing it out and replace a dead one.

Render redeploys the API on each push to `main`. The frontend is deployed with `vercel --prod` from `frontend/`.

## Measuring accuracy

`uv run python -m evals.run test` sends each invoice through the same file reading and extraction as an upload, on the default model only, and saves one result under `evals/results/<prompt version>/<model>/`. A second run asks only about invoices with no result. Nothing is written to the `invoices` table.

`--report` rebuilds the report from those files with no LLM calls: strict accuracy, per field, per type, latency, tokens and cost. An unusable reply is saved as a failure and scores every field wrong (D-18).

## Security

| Risk | Defence |
|---|---|
| Instructions hidden in an invoice | Extraction has no tools. Its output must fit the schema |
| Hidden instructions reaching chat through saved text | Tools only read, SQL is fixed, results are sent as tool messages that the prompt calls data, and text in them is cut to 200 characters |
| Model writes harmful SQL | It can't write SQL. Arguments are typed and passed as parameters, and the database user is read-only |
| Harmful content in an answer | Shown as plain text: no HTML, no remote images |
| Harmful upload | Type, size and page limits. Files are processed in memory and not kept |
| Strangers using up the quota | Limits per visitor and address, a daily limit for the whole app (`DAILY_REQUEST_LIMIT`, 40) and a reserve of the account's shared quota (`QUOTA_RESERVE`, 10) |
| Leaked secrets or invoices | `.env` and `data/downloads/` are ignored by git. Logs hold no invoice text |

**Prompt versions.** `tests/test_prompts.py` holds a hash of each prompt under its version (the extraction one includes the schema), so changing the text without raising `PROMPT_VERSION` fails the suite.

`tests/test_injection.py` checks what our code guarantees. `evals/injection_check.py` tries planted text on the real model, which a mocked test cannot.

The defences limit what an injection can do. They don't guarantee that the model ignores it.
