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
    <section className="space-y-3">
      <div className="flex items-center gap-3">
        <h2 className="text-lg font-semibold">{invoice.vendor ?? "Unknown vendor"}</h2>
        <StatusBadge status={invoice.status} />
      </div>
      <ReviewReasons reasons={invoice.review_reasons} />
      <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        {fields.map(([label, value]) => (
          <div key={label}>
            <dt className="text-gray-500">{label}</dt>
            <dd className="font-medium">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-500/40 text-left text-gray-500">
              <th className="py-1 pr-3 font-normal">Description</th>
              <th className="py-1 pr-3 text-right font-normal">Quantity</th>
              <th className="py-1 pr-3 text-right font-normal">Unit price</th>
              <th className="py-1 text-right font-normal">Amount</th>
            </tr>
          </thead>
          <tbody>
            {invoice.line_items.map((item, index) => (
              <tr key={index} className="border-b border-gray-500/20">
                <td className="py-1 pr-3">{item.description ?? EMPTY}</td>
                <td className="py-1 pr-3 text-right">{formatNumber(item.quantity)}</td>
                <td className="py-1 pr-3 text-right">{formatNumber(item.unit_price)}</td>
                <td className="py-1 text-right">{money(item.amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
