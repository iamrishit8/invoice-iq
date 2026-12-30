import assert from "node:assert/strict";
import { test } from "node:test";

import { changes, toDraft } from "./edit.ts";
import type { Invoice } from "./types.ts";

const invoice: Invoice = {
  id: "1",
  vendor: "Acme Traders",
  invoice_number: "A-1",
  invoice_date: "2026-11-03",
  currency: "INR",
  subtotal: "1000.00",
  tax: "180.00",
  other_charges: null,
  total: "1180.00",
  status: "needs_review",
  review_reasons: [],
  line_items: [
    { description: "Paper", quantity: "4.000", unit_price: "250.0000", amount: "1000.00" },
  ],
  source_kind: "pdf_text",
  is_demo: false,
  created_at: "2026-12-30T10:00:00Z",
};

test("an untouched form changes nothing", () => {
  assert.deepEqual(changes(invoice, toDraft(invoice)), {});
});

test("only the edited field is sent, still as text", () => {
  const draft = toDraft(invoice);
  draft.fields.total = "1180.50";

  assert.deepEqual(changes(invoice, draft), { total: "1180.50" });
});

test("an emptied field is sent as null", () => {
  const draft = toDraft(invoice);
  draft.fields.invoice_number = "  ";

  assert.deepEqual(changes(invoice, draft), { invoice_number: null });
});

test("editing one line item sends the whole list", () => {
  const draft = toDraft(invoice);
  draft.items.push({ description: "Freight", quantity: "", unit_price: "", amount: "50" });

  assert.equal(changes(invoice, draft).line_items?.length, 2);
  assert.deepEqual(changes(invoice, draft).line_items?.[1], {
    description: "Freight",
    quantity: null,
    unit_price: null,
    amount: "50",
  });
});
