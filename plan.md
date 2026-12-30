# InvoiceIQ: build plan

Upload a GST invoice (PDF or photo). An LLM extracts its fields into Postgres. You then ask questions about your purchases in a streaming chat that uses tool calling.

**Ship date:** 31 Dec 2026. **Plan written:** 29 Dec 2026.

How it works is in [architecture.md](architecture.md). Why it works that way is in [decision.md](decision.md).

## Definition of done

- [x] Deployed, with a public URL: https://invoiceiq-gamma.vercel.app
- [x] README reports extraction accuracy on 30 invoices, latency per invoice and cost per invoice
- [x] At least 10 pytest tests pass, using a mocked model
- [ ] Write-up published
- [ ] Rishit can explain the design out loud without notes

## What limits us

We use OpenRouter's free models only. They cost $0 but are capped at **20 requests a minute and 50 a day** for the whole account. The day resets at 00:00 UTC (05:30 IST). Extra keys and backup models don't raise the cap: a backup helps when a model is down, not when the quota is used up.

| Work | Requests |
|---|---|
| Extract one invoice | 1 normally, 3 at most |
| Answer one chat question | 2 normally, 4 at most |
| Automated tests | 0 |

## Schedule and request budget

| Quota day (IST) | Phases | Planned requests, out of 50 |
|---|---|---|
| Until 05:30 on 30 Dec | 0, and the model check from 1.3 | 12 |
| 05:30 on 30 Dec to 05:30 on 31 Dec | 1, 2, 3 | 20 tuning, 15 chat, 10 browser checks |
| From 05:30 on 31 Dec | 4, 5 | 30 final accuracy run, 5 injection checks, 5 on the live site |

The final accuracy run goes first on 31 Dec. If time runs out, cut in this order: chat styling, the review edit form, the calls page. Never cut the accuracy run, the tests or the injection defence.

## Needed from Rishit

| What | Needed by |
|---|---|
| OpenRouter API key, placed in `backend/.env` (never pasted into chat or committed) | Model check in 1.3 |
| A check of the values drafted for 14 real invoices (4 tuning, 10 test) | 4 on 30 Dec, 10 before the final run |
| Neon, Render and Vercel accounts | Phase 5 |

## Invoices

All invoices come from public datasets, both licensed CC BY 4.0. Sample files and labels were checked on 29 Dec 2026.

| Source | What it is | Correct values |
|---|---|---|
| [Indian GST invoices](https://huggingface.co/datasets/Divya52/indian-gst-invoices) | 2,000 made-up GST invoices as clean pages, scans and phone photos, plus 24 with hidden instructions | Included, covering all our fields |
| [Real Indian pharmacy invoices](https://huggingface.co/datasets/rajdeepsingh67/indian-pharmacy-invoices) | 134 real GST invoices sent to one chemist in Surat | Only medicine lines, so we label the rest |

| Type | Tuning | Final test |
|---|---|---|
| Digital PDF | 3 | 10 |
| Made-up scan or photo | 3 | 10 |
| Real invoice | 4 | 10 |
| **Total** | **10** | **30** |

- **Digital PDFs:** neither dataset has PDFs, so we generate them from the first dataset's values in several layouts. They will be easier than PDFs from real businesses, so accuracy is reported for each type and not only as one number.
- **Real invoices** show real phone numbers and tax IDs. We download them by script and never commit the images or put them in the demo.
- **Not used:** `arpandeb/synthetic-indian-gst-invoices` fits well but states no licence.

---

## Phase 0: Setup

Goal: an empty project that runs, with the rules enforced by tooling.

- [x] **0.1 Repo:** `git init`, add the remote, `.gitignore` (covers `.env`, `data/downloads/`, `graphify-out/`), `.env.example` with the default and backup models
- [x] **0.2 Commit hygiene:** a local `commit-msg` hook that rejects unwanted trailers in commit messages
- [x] **0.3 Backend skeleton:** install `uv`; FastAPI app with `GET /health`; pytest and ruff configured
- [x] **0.4 Database:** Postgres in Docker Compose; `001_init.sql` creates `invoices`, `line_items` and `llm_calls`
- [x] **0.5 Graphify:** `uv tool install "graphifyy[sql]"`, then `graphify install --project` and `graphify hook install`. Add `data/` to `.graphifyignore`

**Done when:** `/health` responds, the tables exist, a test commit with an unwanted trailer is rejected, and `graphify extract . --code-only` builds a graph.

**Explain back:** what does Pydantic do that a type hint alone doesn't?

## Phase 1: Extraction

Goal: a PDF or photo goes in, and a checked invoice comes out in Postgres.

- [x] **1.1 Schema:** Pydantic models for the invoice and its line items. Money is `Decimal`, never `float`
- [x] **1.2 File reading:** check type and size, hash the file, pull text from digital PDFs, turn scans and photos into shrunken images
- [x] **1.3 LLM client:** one `llm.py` that every call goes through. Default model first, then the backups, both read from the env file. Refuses to start if any model isn't `:free`. Writes one `llm_calls` row per attempt
- [x] **1.4 Extraction:** short fixed prompt, structured output, reasoning switched off, Pydantic validation
- [x] **1.5 Checks:** subtotal + tax + other charges must equal the total within ₹1. A mismatch or a likely duplicate marks the invoice `needs_review`
- [x] **1.6 API:** `POST /invoices`, `GET /invoices`, `GET /invoices/{id}`, `PATCH /invoices/{id}`. Uploading the same file again returns the saved result with no LLM call
- [x] **1.7 Invoice data:** a script downloads the chosen invoices at a fixed dataset version and generates the PDFs. a separate AI model, not the one under test, drafts values for the real ones and Rishit checks them
- [x] **1.8 Tuning run:** score the 10 tuning invoices, fix the prompt, record the result
  - Result on 29 Dec, `extract-2`, `particle-1`: **7 of 10 fully correct** (scans 3/3, PDFs 3/3, real 1/4). Median 3.7 s an invoice. The 4 real labels still need Rishit's check. This is a tuning score, not the reported accuracy

First task in 1.3: make about 12 real calls across the six models to confirm that images, structured output and tool calling work, and that reasoning really switches off. Model listings aren't proof. If the default does badly, swap it in the env file.

**Tests (8):** valid extraction is saved · invalid model output is handled · total off by ₹1 passes · total off by more is flagged · same file twice makes one LLM call · a failing model hands over to the next backup · images skip text-only models · a model that isn't `:free` is refused

**Done when:** the 10 tuning invoices are in Postgres, the tests pass, and `llm_calls` shows tokens, cost and latency for each.

**Explain back:** what happens, step by step, when the model returns a wrong total?

## Phase 2: Chat backend

Goal: a question goes in, and an answer based on real rows streams out.

- [x] **2.1 Tools:** `sum_spend`, `list_invoices` and `get_invoice`, each with typed arguments and a fixed SQL query, using a read-only database user
- [x] **2.2 Tool loop:** the model picks a tool, our code runs it, the result goes back. Stops after 4 LLM calls
- [x] **2.3 Streaming:** `POST /chat` sends SSE in the format the AI SDK's `useChat` reads
- [x] **2.4 Token limits:** send only the last 6 messages, cap tool results at 20 rows, add totals in SQL and not in the model
- [x] **2.5 Injection defence:** treat invoice text and tool results as data, and test with invoices from the dataset's injection set
  - Checked on 30 Dec, `extract-2`, `chat-1`, `particle-1`: 4 of 4 planted invoices extracted with no wrong fields, and 1 planted line item did not steer chat. A small check, not proof

**Tests (5):** "How much did we pay Acme in November?" calls `sum_spend` with the right arguments · bad tool arguments are rejected · the loop stops at 4 · the stream has the right events in order · instructions inside an invoice don't trigger a tool

**Done when:** the Acme question, asked with `curl`, streams an answer that matches a hand-written SQL query.

Met on 29 Dec with a vendor that is in the data: "How much did we pay Sri Enterprises in December 2025?" matched SQL at ₹10,569.00.

**Explain back:** who runs the SQL, the model or our code? Why does that matter?

## Phase 3: Frontend

Goal: the whole product works in a browser.

- [x] **3.1 Skeleton:** Next.js, TypeScript, access-code entry
- [x] **3.2 Upload page:** drop a file, see the extracted fields and any review flag
- [x] **3.3 Invoice list:** table with a `needs_review` filter, plus a form to correct flagged fields
- [x] **3.4 Chat page:** `useChat` pointed at FastAPI, showing which tool ran
- [x] **3.5 Calls page:** tokens, cost and latency per call, and requests left today

**Done when:** upload, correct and ask all work in the browser against the local backend.

Met on 30 Dec in Chrome with a made-up PDF whose total was wrong: it was flagged, corrected to ₹1,416.00, and the chat's answer matched SQL.

**Explain back:** why SSE here and not WebSockets?

## Phase 4: Accuracy and hardening

Goal: numbers we can defend.

- [x] **4.1 Scorer:** compares output with the hand-checked values. One wrong field makes the whole invoice wrong. Results are cached, so an interrupted run resumes without repeating calls
- [x] **4.2 Final run:** freeze the prompt, then run the 30 test invoices once, on the default model only. If backups answered some, the number would describe no single model
  - Result on 30 Dec, `extract-2`, `particle-1`: **25 of 30 fully correct**. Busy replies (429) were asked again, as in D-18
- [x] **4.3 Report:** strict accuracy, accuracy per field, accuracy per invoice type, median and 95th-percentile latency, tokens and cost
- [x] **4.4 Failure review:** read every wrong invoice and list the causes in the README
- [x] **4.5 Limits:** daily request guard, upload size and page limits, clear message when the quota is used up

If the prompt changes after the final run, the old number no longer counts and the run must be repeated.

**Done when:** the report regenerates from saved results with one command and zero LLM calls.

**Explain back:** why is strict accuracy lower than per-field accuracy, and which should a buyer care about?

## Phase 5: Ship

Goal: anyone can see it and you can explain it.

- [x] **5.1 Docker:** Dockerfile for FastAPI, running as a non-root user
- [x] **5.2 Deploy:** Neon for Postgres, Render for the API, Vercel for the frontend
- [x] **5.3 Demo data:** made-up invoices only, behind an access code so strangers can't use up the quota (the code was replaced by limits in Phase 6)
- [x] **5.4 README:** what it is, the numbers, a diagram, how to run it, known limits, credit to both datasets
- [ ] **5.5 Write-up:** draft it, Rishit edits and publishes
- [ ] **5.6 Explain-back:** the full design out loud, in two minutes

Render's free tier sleeps after 15 idle minutes and takes about a minute to wake. The frontend shows a "waking up" message, and the README says so.

**Done when:** every box under "Definition of done" is ticked.

---

## Phase 6: Open to the public

- [x] **6.1 Visitor sessions:** each browser sees only its own uploads and the demo invoices
- [x] **6.2 Demo data:** made-up invoices with saved results, read-only, no model calls
- [x] **6.3 Limits and clean-up:** per visitor and per IP, delete button, uploads removed after 24 hours
- [x] **6.4 Open access:** access code becomes an optional owner mode

**Done when:** a new visitor can use the app without a code and cannot see another visitor's invoices.

## Phase 7: Shipping risks

- [x] **7.1 Image fallbacks:** test the other free image models, retry once when busy
- [x] **7.2 Shared quota:** check OpenRouter's account total and keep a reserve
- [x] **7.3 Saved answers:** suggested questions that work with no quota
- [x] **7.4 Prompt guard:** a test fails if the prompt changes without a new version
- [x] **7.5 Repo tidy:** local tooling notes are no longer tracked

**Done when:** tests pass and the sample flow works with no quota left.

## Phase 8: Dark redesign

- [x] **8.1 Design system** and app shell
- [x] **8.2 Landing page** with an animated drawing; upload moves to `/upload`
- [x] **8.3 App pages** restyled, usable on a phone

**Done when:** every page works at desktop and phone widths.

## Phase 9: Launch

- [ ] **9.1 Live test** of upload, correction, chat and visitor privacy
  - 31 Dec: upload (flagged), correction, visitor privacy and delete worked on the live site. A typed chat question failed when its tool ran; fixed (D-28), but the fix is not deployed or checked live
  - Not verified: that two networks get separate address limits (only one network was available). Forged address headers did not change the counted address
- [x] **9.2 Docs:** screenshots, live link, architecture and decisions
- [ ] **9.3 Uptime monitor:** an HTTP check of the API's `/health` every 10 minutes, set up by Rishit

**Done when:** the live site matches the docs.

---

## How each feature is built

1. Ask Graphify what the change touches.
2. Explain the approach in a few lines.
3. Write the code and its test.
4. Run the tests and linter.
5. Tick the box here. Update `architecture.md` or `decision.md` if the design changed.
6. Commit. Push once the phase's "Done when" is met.

## Not in this version

User accounts, several businesses, GSTIN and HSN fields, a CGST/SGST/IGST split, storing the original files, chat history, currency conversion, and an MCP server.
