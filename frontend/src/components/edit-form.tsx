"use client";

import { useState } from "react";

import { Eyebrow } from "@/components/ui";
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
    <form onSubmit={save} className="band space-y-6 border-b border-line bg-panel">
      <div className="space-y-3">
        <Eyebrow>Review</Eyebrow>
        <h2 className="text-2xl font-semibold tracking-tight">Correct this invoice</h2>
      </div>
      <div className="grid gap-3 sm:grid-cols-4">
        {FIELDS.map(([name, label, kind]) => (
          <label key={name} className="label">
            {label}
            <input
              className="field mt-2 font-sans tracking-normal text-paper normal-case"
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

      <fieldset className="space-y-3">
        <legend className="label mb-3">Line items</legend>
        {draft.items.map((item, index) => (
          <div key={index} className="grid grid-cols-[1fr_1fr_1fr_auto] gap-2 max-sm:border-b max-sm:border-line max-sm:pb-3 sm:grid-cols-[3fr_1fr_1fr_1fr_auto]">
            {ITEM_FIELDS.map(([name, label]) => (
              <input
                key={name}
                className={name === "description" ? "field max-sm:col-span-4" : "field"}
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

      {error && (
        <p role="alert" className="error-box">
          {error}
        </p>
      )}
      <button className="btn" disabled={busy}>
        {busy ? "Saving…" : "Save and mark reviewed"}
      </button>
    </form>
  );
}
