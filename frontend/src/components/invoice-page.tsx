"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { EditForm } from "@/components/edit-form";
import { InvoiceView } from "@/components/invoice-view";
import { Loading, Marks } from "@/components/ui";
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

  return (
    <>
      <div className="relative border-b border-line">
        <Marks />
        <Link href="/invoices" className="label inline-flex items-center gap-3 px-5 py-4 hover:text-coral sm:px-10">
          <span aria-hidden>‹</span> All invoices
        </Link>
      </div>
      {error && (
        <div className="band">
          <p role="alert" className="error-box">
            {error}
          </p>
        </div>
      )}
      {!invoice && !error && <Loading />}
      {invoice && !error && (
        <>
          <InvoiceView invoice={invoice} />
          {version > 0 && (
            <p role="status" className="band border-b border-line !py-4 text-sm text-ok">
              Saved.
            </p>
          )}
          {invoice.is_demo ? (
            <p className="band text-sm text-muted">This is a sample invoice, so it can&apos;t be changed.</p>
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
              <div className="band flex flex-col items-start gap-3 !py-6">
                {deleteError && (
                  <p role="alert" className="error-box">
                    {deleteError}
                  </p>
                )}
                <button className="btn-quiet" disabled={deleting} onClick={remove}>
                  {deleting ? "Deleting…" : "Delete this invoice"}
                </button>
              </div>
            </>
          )}
        </>
      )}
    </>
  );
}
