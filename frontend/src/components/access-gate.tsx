"use client";

import { useState, useSyncExternalStore } from "react";

import { Nav } from "@/components/nav";
import { accessCode } from "@/lib/access-code";
import { ACCESS_HEADER, api } from "@/lib/api";

/** Shows the app only once an access code has been accepted by the API. */
export function AccessGate({ children }: { children: React.ReactNode }) {
  // The server has no localStorage: it renders "undefined", and the browser fills it in.
  const code = useSyncExternalStore(accessCode.subscribe, accessCode.get, () => undefined);

  if (code === undefined) return null;
  if (code === null) return <CodeForm />;
  return (
    <>
      <Nav />
      <main className="mx-auto w-full max-w-4xl px-4 py-6">{children}</main>
    </>
  );
}

function CodeForm() {
  const [value, setValue] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      // Any protected route will do. This one costs no model request.
      await api("/invoices?limit=1", { headers: { [ACCESS_HEADER]: value } });
      accessCode.set(value);
    } catch (caught) {
      setError((caught as Error).message);
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto mt-24 w-full max-w-sm px-4">
      <h1 className="mb-4 text-2xl font-semibold">InvoiceIQ</h1>
      <form onSubmit={submit} className="space-y-3">
        <label className="block text-sm">
          Access code
          <input
            type="password"
            className="field mt-1"
            value={value}
            onChange={(event) => setValue(event.target.value)}
            autoFocus
            required
          />
        </label>
        {error && <p className="error-box">{error}</p>}
        <button className="btn" disabled={busy || !value}>
          {busy ? "Checking…" : "Enter"}
        </button>
      </form>
    </main>
  );
}
