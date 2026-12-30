/** The API's JSON. Money and quantities arrive as strings, so they are never rounded as floats. */

export type Status = "ok" | "needs_review" | "reviewed";

export interface LineItem {
  description: string | null;
  quantity: string | null;
  unit_price: string | null;
  amount: string | null;
}

export interface InvoiceSummary {
  id: string;
  vendor: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  currency: string | null;
  total: string | null;
  status: Status;
  review_reasons: string[];
  /** A made-up sample that everyone sees and nobody can change. */
  is_demo: boolean;
}

export interface Invoice extends InvoiceSummary {
  subtotal: string | null;
  tax: string | null;
  other_charges: string | null;
  line_items: LineItem[];
  source_kind: "pdf_text" | "image";
  created_at: string;
}
