"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatusBadge } from "@/components/status";
import { api } from "@/lib/api";
import { describeReason, EMPTY, formatMoney } from "@/lib/format";
import type { InvoiceSummary, Status } from "@/lib/types";

const FILTERS: [Status | "", string][] = [
  ["", "All"],
  ["needs_review", "Needs review"],
  ["ok", "OK"],
  ["reviewed", "Reviewed"],
];
const LIMIT = 200; // the most the API returns

export default function InvoicesPage() {
  const [status, setStatus] = useState<Status | "">("");
  // The rows remember which filter they belong to, so old ones are never shown under a new one.
  const [result, setResult] = useState<{ status: string; rows: InvoiceSummary[] } | null>(null);
  const [error, setError] = useState("");
  const rows = result?.status === status ? result.rows : null;

  useEffect(() => {
    const query = status ? `&status=${status}` : "";
    api<InvoiceSummary[]>(`/invoices?limit=${LIMIT}${query}`)
      .then((found) => {
        setResult({ status, rows: found });
        setError("");
      })
      .catch((caught: Error) => setError(caught.message));
  }, [status]);

  return (
    <div className="band space-y-4">
      <h1 className="text-2xl font-semibold">Invoices</h1>
      <div className="flex gap-2">
        {FILTERS.map(([value, label]) => (
          <button
            key={value}
            className={value === status ? "btn" : "btn-quiet"}
            aria-pressed={value === status}
            onClick={() => setStatus(value)}
          >
            {label}
          </button>
        ))}
      </div>
      {error && <p className="error-box">{error}</p>}
      {!rows && !error && <p className="text-sm">Loading…</p>}
      {rows?.length === 0 && <p className="text-sm">No invoices here.</p>}
      {rows && rows.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-500/40 text-left text-gray-500">
                <th className="py-1 pr-3 font-normal">Vendor</th>
                <th className="py-1 pr-3 font-normal">Number</th>
                <th className="py-1 pr-3 font-normal">Date</th>
                <th className="py-1 pr-3 text-right font-normal">Total</th>
                <th className="py-1 font-normal">Status</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id} className="border-b border-gray-500/20 align-top">
                  <td className="py-1.5 pr-3">
                    <Link href={`/invoices/${row.id}`} className="underline">
                      {row.vendor ?? "Unknown vendor"}
                    </Link>
                    {row.is_demo && <span className="ml-2 text-xs text-gray-500">Sample</span>}
                  </td>
                  <td className="py-1.5 pr-3">{row.invoice_number ?? EMPTY}</td>
                  <td className="py-1.5 pr-3 whitespace-nowrap">{row.invoice_date ?? EMPTY}</td>
                  <td className="py-1.5 pr-3 text-right whitespace-nowrap">
                    {formatMoney(row.total, row.currency)}
                  </td>
                  <td className="py-1.5">
                    <StatusBadge status={row.status} />
                    {row.review_reasons.length > 0 && (
                      <div className="text-xs text-gray-500">
                        {row.review_reasons.map(describeReason).join(". ")}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {rows?.length === LIMIT && (
        <p className="text-sm text-gray-500">Only the newest {LIMIT} are shown.</p>
      )}
    </div>
  );
}
