/** The correction form. Inputs hold text, and only what a person changed is sent back. */

import type { Invoice, LineItem } from "./types.ts";

export const FIELDS = [
  ["vendor", "Vendor", "text"],
  ["invoice_number", "Invoice number", "text"],
  ["invoice_date", "Date", "date"],
  ["currency", "Currency", "text"],
  ["subtotal", "Subtotal", "decimal"],
  ["tax", "Tax", "decimal"],
  ["other_charges", "Other charges", "decimal"],
  ["total", "Total", "decimal"],
] as const;

export const ITEM_FIELDS = [
  ["description", "Description"],
  ["quantity", "Quantity"],
  ["unit_price", "Unit price"],
  ["amount", "Amount"],
] as const;

type Field = (typeof FIELDS)[number][0];
type ItemField = (typeof ITEM_FIELDS)[number][0];

export interface Draft {
  fields: Record<Field, string>;
  items: Record<ItemField, string>[];
}

export type Changes = Partial<Record<Field, string | null>> & { line_items?: LineItem[] };

export const EMPTY_ITEM: Draft["items"][number] = {
  description: "",
  quantity: "",
  unit_price: "",
  amount: "",
};

export function toDraft(invoice: Invoice): Draft {
  return {
    fields: Object.fromEntries(
      FIELDS.map(([name]) => [name, invoice[name] ?? ""]),
    ) as Draft["fields"],
    items: invoice.line_items.map(
      (item) =>
        Object.fromEntries(
          ITEM_FIELDS.map(([name]) => [name, item[name] ?? ""]),
        ) as Draft["items"][number],
    ),
  };
}

// An emptied box means "the invoice does not say", which is null and not "".
const orNull = (text: string): string | null => text.trim() || null;

export function changes(invoice: Invoice, draft: Draft): Changes {
  const before = toDraft(invoice);
  const result: Changes = {};
  for (const [name] of FIELDS) {
    if (draft.fields[name] !== before.fields[name]) result[name] = orNull(draft.fields[name]);
  }
  // Line items are replaced as a whole, so send all of them if any one changed.
  if (JSON.stringify(draft.items) !== JSON.stringify(before.items)) {
    result.line_items = draft.items.map((item) => ({
      description: orNull(item.description),
      quantity: orNull(item.quantity),
      unit_price: orNull(item.unit_price),
      amount: orNull(item.amount),
    }));
  }
  return result;
}
