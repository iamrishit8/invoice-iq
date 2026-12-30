"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatusBadge } from "@/components/status";
import { Loading, PageHead } from "@/components/ui";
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
    <>
      <PageHead eyebrow="Invoices" title="Every bill," accent="in one place.">
        <p>
          Your uploads and the made-up samples everyone shares. A bill that fails a check is marked for review until a
          person has looked at it.
        </p>
      </PageHead>
      <div className="flex flex-wrap items-stretch justify-between border-b border-line">
        <div role="group" aria-label="Filter by status" className="flex">
          {FILTERS.map(([value, label]) => (
            <button
              key={value}
              className={`cursor-pointer border-r border-line px-4 py-3 text-sm font-semibold -outline-offset-2 sm:px-7 ${
                value === status ? "bg-paper text-ink" : "text-muted hover:bg-raised hover:text-paper"
              }`}
              aria-pressed={value === status}
              onClick={() => setStatus(value)}
            >
              {label}
            </button>
          ))}
        </div>
        <Link href="/upload" className="label flex items-center gap-3 px-5 py-3 hover:text-coral max-sm:hidden sm:px-10">
          Add one <span aria-hidden>›</span>
        </Link>
      </div>
      {error && (
        <div className="band">
          <p role="alert" className="error-box">
            {error}
          </p>
        </div>
      )}
      {!rows && !error && <Loading />}
      {rows?.length === 0 && <p className="band text-sm text-muted">No invoices here.</p>}
      {rows && rows.length > 0 && (
        <table className="stack-table">
          <thead>
            <tr>
              <th>Vendor</th>
              <th>Number</th>
              <th>Date</th>
              <th className="!text-right">Total</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td>
                  <Link href={`/invoices/${row.id}`} className="font-semibold underline-offset-4 hover:text-coral hover:underline">
                    {row.vendor ?? "Unknown vendor"}
                  </Link>
                  {row.is_demo && <span className="label ml-3 border border-line px-1.5 py-0.5">Sample</span>}
                </td>
                <td data-label="Number">{row.invoice_number ?? EMPTY}</td>
                <td data-label="Date" className="whitespace-nowrap">
                  {row.invoice_date ?? EMPTY}
                </td>
                <td data-label="Total" className="font-semibold whitespace-nowrap md:text-right">
                  {formatMoney(row.total, row.currency)}
                </td>
                <td data-label="Status">
                  <div className="space-y-1.5">
                    <StatusBadge status={row.status} />
                    {row.review_reasons.length > 0 && (
                      <div className="text-xs text-muted md:max-w-56">
                        {row.review_reasons.map(describeReason).join(". ")}
                      </div>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {rows?.length === LIMIT && <p className="band label">Only the newest {LIMIT} are shown.</p>}
    </>
  );
}
