"use client";

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import { EMPTY, formatCost } from "@/lib/format";

interface Call {
  id: number;
  created_at: string;
  purpose: string;
  model: string;
  input_tokens: number | null;
  output_tokens: number | null;
  cached_tokens: number | null;
  cost_usd: string | null;
  list_price_usd: string | null;
  latency_ms: number;
  status: string;
  error: string | null;
}

interface CallLog {
  calls: Call[];
  quota: { used: number; limit: number; remaining: number } | null;
}

const HEADINGS = ["When", "Purpose", "Model", "Status", "In", "Out", "Cached", "Seconds", "Cost", "Paid price"];

export default function CallsPage() {
  const [log, setLog] = useState<CallLog | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<CallLog>("/calls")
      .then((found) => {
        setLog(found);
        setError("");
      })
      .catch((caught: Error) => setError(caught.message));
  }, []);
  useEffect(load, [load]);

  return (
    <div className="band space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Model calls</h1>
        <button className="btn-quiet" onClick={load}>
          Refresh
        </button>
      </div>
      {error && <p className="error-box">{error}</p>}
      {!log && !error && <p className="text-sm">Loading…</p>}
      {log && (
        <>
          <p className="text-sm">
            {log.quota
              ? `${log.quota.remaining} of ${log.quota.limit} free requests left today. The count resets at 05:30 IST.`
              : "Could not ask OpenRouter how many requests are left."}
          </p>
          <p className="text-sm text-gray-500">
            Cost is what was charged. Paid price is what the same tokens would cost on the paid
            version of the model, where there is one.
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-xs whitespace-nowrap">
              <thead>
                <tr className="border-b border-gray-500/40 text-left text-gray-500">
                  {HEADINGS.map((heading) => (
                    <th key={heading} className="py-1 pr-3 font-normal">
                      {heading}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {log.calls.map((call) => (
                  <tr key={call.id} className="border-b border-gray-500/20">
                    {[
                      new Date(call.created_at).toLocaleString("en-IN", {
                        timeZone: "Asia/Kolkata",
                        dateStyle: "short",
                        timeStyle: "medium",
                      }),
                      call.purpose,
                      call.model,
                      call.status,
                      call.input_tokens ?? EMPTY,
                      call.output_tokens ?? EMPTY,
                      call.cached_tokens ?? EMPTY,
                      (call.latency_ms / 1000).toFixed(1),
                      formatCost(call.cost_usd),
                      formatCost(call.list_price_usd),
                    ].map((value, index) => (
                      <td key={HEADINGS[index]} className="py-1 pr-3" title={call.error ?? undefined}>
                        {value}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {log.calls.length === 0 && <p className="text-sm">No calls yet.</p>}
        </>
      )}
    </div>
  );
}
