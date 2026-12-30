import { ReviewReasons, StatusBadge } from "@/components/status";
import { EMPTY, formatMoney, formatNumber } from "@/lib/format";
import type { Invoice } from "@/lib/types";

export function InvoiceView({ invoice }: { invoice: Invoice }) {
  const money = (value: string | null) => formatMoney(value, invoice.currency);
  const fields: [string, string][] = [
    ["Invoice number", invoice.invoice_number ?? EMPTY],
    ["Date", invoice.invoice_date ?? EMPTY],
    ["Currency", invoice.currency ?? EMPTY],
    ["Subtotal", money(invoice.subtotal)],
    ["Tax", money(invoice.tax)],
    ["Other charges", money(invoice.other_charges)],
    ["Total", money(invoice.total)],
    ["Read from", invoice.source_kind === "pdf_text" ? "PDF text" : "Image"],
  ];

  return (
    <section className="border-b border-line">
      <div className="band space-y-4 !pb-6">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <h2 className="text-3xl leading-tight font-semibold tracking-tight break-words sm:text-4xl">
            {invoice.vendor ?? "Unknown vendor"}
          </h2>
          <StatusBadge status={invoice.status} />
        </div>
        <ReviewReasons reasons={invoice.review_reasons} />
      </div>
      <dl className="grid grid-cols-2 gap-px border-y border-line bg-line sm:grid-cols-4">
        {fields.map(([label, value]) => (
          <div key={label} className={`space-y-1.5 px-5 py-4 ${label === "Total" ? "bg-raised" : "bg-ink"} sm:px-10`}>
            <dt className="label">{label}</dt>
            <dd className={`break-words ${label === "Total" ? "text-xl font-semibold text-coral" : "font-medium"}`}>
              {value}
            </dd>
          </div>
        ))}
      </dl>
      <table className="stack-table">
        <thead>
          <tr>
            <th>Description</th>
            <th className="!text-right">Quantity</th>
            <th className="!text-right">Unit price</th>
            <th className="!text-right">Amount</th>
          </tr>
        </thead>
        <tbody>
          {invoice.line_items.map((item, index) => (
            <tr key={index}>
              <td>{item.description ?? EMPTY}</td>
              <td data-label="Quantity" className="md:text-right">
                {formatNumber(item.quantity)}
              </td>
              <td data-label="Unit price" className="md:text-right">
                {formatNumber(item.unit_price)}
              </td>
              <td data-label="Amount" className="md:text-right">
                {money(item.amount)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
