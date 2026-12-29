"use client";

import { useState } from "react";

import { api } from "@/lib/api";
import { changes, type Draft, EMPTY_ITEM, FIELDS, ITEM_FIELDS, toDraft } from "@/lib/edit";
import type { Invoice } from "@/lib/types";

export function EditForm({
  invoice,
  onSaved,
}: {
  invoice: Invoice;
  onSaved: (saved: Invoice) => void;
}) {
  const [draft, setDraft] = useState<Draft>(() => toDraft(invoice));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function setItem(index: number, name: string, value: string) {
    const items = draft.items.map((item, i) => (i === index ? { ...item, [name]: value } : item));
    setDraft({ ...draft, items });
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const saved = await api<Invoice>(`/invoices/${invoice.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(changes(invoice, draft)),
      });
      onSaved(saved);
    } catch (caught) {
      setError((caught as Error).message);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="space-y-4 rounded-lg border border-gray-500/40 p-4">
      <h2 className="font-semibold">Correct this invoice</h2>
      <div className="grid gap-3 sm:grid-cols-4">
        {FIELDS.map(([name, label, kind]) => (
          <label key={name} className="text-sm">
            {label}
            <input
              className="field mt-1"
              type={kind === "date" ? "date" : "text"}
              inputMode={kind === "decimal" ? "decimal" : undefined}
              value={draft.fields[name]}
              onChange={(event) =>
                setDraft({ ...draft, fields: { ...draft.fields, [name]: event.target.value } })
              }
            />
          </label>
        ))}
      </div>

      <fieldset className="space-y-2">
        <legend className="mb-1 text-sm font-medium">Line items</legend>
        {draft.items.map((item, index) => (
          <div key={index} className="grid grid-cols-[3fr_1fr_1fr_1fr_auto] gap-2">
            {ITEM_FIELDS.map(([name, label]) => (
              <input
                key={name}
                className="field"
                aria-label={`${label}, line ${index + 1}`}
                placeholder={label}
                value={item[name]}
                onChange={(event) => setItem(index, name, event.target.value)}
              />
            ))}
            <button
              type="button"
              className="btn-quiet"
              aria-label={`Remove line ${index + 1}`}
              onClick={() => setDraft({ ...draft, items: draft.items.filter((_, i) => i !== index) })}
            >
              ×
            </button>
          </div>
        ))}
        <button
          type="button"
          className="btn-quiet"
          onClick={() => setDraft({ ...draft, items: [...draft.items, { ...EMPTY_ITEM }] })}
        >
          Add line
        </button>
      </fieldset>

      {error && <p className="error-box">{error}</p>}
      <button className="btn" disabled={busy}>
        {busy ? "Saving…" : "Save and mark reviewed"}
      </button>
    </form>
  );
}
