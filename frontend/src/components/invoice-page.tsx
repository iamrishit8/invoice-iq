"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { EditForm } from "@/components/edit-form";
import { InvoiceView } from "@/components/invoice-view";
import { api, API_URL, apiFetch } from "@/lib/api";
import type { Invoice } from "@/lib/types";

export function InvoicePage({ id }: { id: string }) {
  const [invoice, setInvoice] = useState<Invoice | null>(null);
  const [error, setError] = useState("");
  // Changing the form's key after a save refills it with what the server stored.
  const [version, setVersion] = useState(0);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const router = useRouter();

  async function remove() {
    if (!window.confirm("Delete this invoice? This cannot be undone.")) return;
    setDeleting(true);
    setDeleteError("");
    try {
      await apiFetch(`${API_URL}/invoices/${encodeURIComponent(id)}`, { method: "DELETE" });
      router.push("/invoices");
    } catch (caught) {
      setDeleteError((caught as Error).message);
      setDeleting(false);
    }
  }

  useEffect(() => {
    api<Invoice>(`/invoices/${encodeURIComponent(id)}`)
      .then(setInvoice)
      .catch((caught: Error) => setError(caught.message));
  }, [id]);

  if (error) return <p className="error-box">{error}</p>;
  if (!invoice) return <p className="text-sm">Loading…</p>;
  return (
    <div className="band space-y-6">
      <InvoiceView invoice={invoice} />
      {version > 0 && <p className="text-sm">Saved.</p>}
      {invoice.is_demo ? (
        <p className="text-sm text-gray-500">This is a sample invoice, so it can&apos;t be changed.</p>
      ) : (
        <>
          <EditForm
            key={version}
            invoice={invoice}
            onSaved={(saved) => {
              setInvoice(saved);
              setVersion(version + 1);
            }}
          />
          {deleteError && <p className="error-box">{deleteError}</p>}
          <button className="btn-quiet" disabled={deleting} onClick={remove}>
            {deleting ? "Deleting…" : "Delete this invoice"}
          </button>
        </>
      )}
    </div>
  );
}
