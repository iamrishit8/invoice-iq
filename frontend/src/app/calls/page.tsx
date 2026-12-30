"use client";

import { useCallback, useEffect, useState } from "react";

import { Loading, PageHead } from "@/components/ui";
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
    <>
      <PageHead eyebrow="Model calls" title="Every request," accent="counted.">
        <p>
          Tokens, time and cost for each model call made for you. Cost is what was charged. Paid price is what the same
          tokens would cost on the paid version of the model, where there is one.
        </p>
      </PageHead>
      {error && (
        <div className="band">
          <p role="alert" className="error-box">
            {error}
          </p>
        </div>
      )}
      {!log && !error && <Loading />}
      {log && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-5 border-b border-line bg-panel px-5 py-5 sm:px-10">
            <div className="grow space-y-3">
              <p className="text-sm">
                {log.quota
                  ? `${log.quota.remaining} of ${log.quota.limit} free requests left today. The count resets at 05:30 IST.`
                  : "Could not ask OpenRouter how many requests are left."}
              </p>
              {log.quota && (
                <div aria-hidden className="flex max-w-xl gap-px">
                  {Array.from({ length: log.quota.limit }, (_, i) => (
                    <span key={i} className={`h-4 grow ${i < log.quota!.remaining ? "bg-coral" : "bg-line"}`} />
                  ))}
                </div>
              )}
            </div>
            <button className="btn-quiet" onClick={load}>
              Refresh
            </button>
          </div>
          {log.calls.length > 0 && (
            // Ten columns are too many for a tablet, so the table may scroll inside its own box.
            <div className="overflow-x-auto">
              <table className="stack-table md:!text-xs md:whitespace-nowrap">
                <thead>
                  <tr>
                    {HEADINGS.map((heading) => (
                      <th key={heading}>{heading}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {log.calls.map((call) => (
                    <tr key={call.id}>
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
                        <td
                          key={HEADINGS[index]}
                          data-label={HEADINGS[index]}
                          className={`max-md:break-all ${HEADINGS[index] === "Status" && value !== "ok" ? "text-warn" : ""}`}
                          title={call.error ?? undefined}
                        >
                          {value}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {log.calls.length === 0 && <p className="band text-sm text-muted">No calls yet.</p>}
        </>
      )}
    </>
  );
}
