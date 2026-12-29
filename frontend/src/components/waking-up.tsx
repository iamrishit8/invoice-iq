"use client";

import { useEffect, useState } from "react";

import { API_URL } from "@/lib/api";

const SLOW_AFTER_MS = 3000;

/** The free API host sleeps when idle, so the first request can take about a minute. */
export function WakingUp() {
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    const done = () => {
      clearTimeout(timer);
      setSlow(false);
    };
    // /health needs no access code. A failure is left for the page's own requests to report.
    fetch(`${API_URL}/health`).then(done, done);
    return () => clearTimeout(timer);
  }, []);

  if (!slow) return null;
  return (
    <p role="status" className="bg-blue-500/15 px-4 py-2 text-center text-sm">
      The server is waking up. This can take about a minute.
    </p>
  );
}
