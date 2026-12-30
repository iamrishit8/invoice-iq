"use client";

import { useState, useSyncExternalStore } from "react";

import { accessCode } from "@/lib/access-code";
import { ACCESS_HEADER, api } from "@/lib/api";

/** A quiet link in the footer. The owner's code lifts the daily limits; nobody else needs it. */
export function OwnerAccess() {
  // The server has no localStorage: it renders "undefined", and the browser fills it in.
  const code = useSyncExternalStore(accessCode.subscribe, accessCode.get, () => undefined);
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Reloading makes every page fetch again with, or without, the code.
  function switchTo(next: string | null) {
    accessCode.set(next);
    window.location.reload();
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      // Any protected route will do. This one costs no model request.
      await api("/invoices?limit=1", { headers: { [ACCESS_HEADER]: value } });
      switchTo(value);
    } catch (caught) {
      setError((caught as Error).message);
      setBusy(false);
    }
  }

  if (code === undefined) return null;
  if (code !== null) {
    return (
      <button className="cursor-pointer underline underline-offset-4 hover:text-coral" onClick={() => switchTo(null)}>
        Leave owner mode
      </button>
    );
  }
  if (!open) {
    return (
      <button className="cursor-pointer underline underline-offset-4 hover:text-coral" onClick={() => setOpen(true)}>
        Owner access
      </button>
    );
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap items-center gap-2">
      <input
        type="password"
        className="field w-56"
        aria-label="Access code"
        placeholder="Access code"
        value={value}
        onChange={(event) => setValue(event.target.value)}
        autoFocus
        required
      />
      <button className="btn" disabled={busy || !value}>
        {busy ? "Checking…" : "Enter"}
      </button>
      {error && <p className="error-box">{error}</p>}
    </form>
  );
}
