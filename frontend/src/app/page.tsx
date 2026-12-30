"use client";

import Link from "next/link";
import { useState } from "react";

import { InvoiceView } from "@/components/invoice-view";
import { API_URL, apiFetch } from "@/lib/api";
import { SAMPLES } from "@/lib/samples";
import type { Invoice } from "@/lib/types";

type State =
  | { step: "idle" }
  | { step: "reading"; name: string }
  | { step: "done"; invoice: Invoice; seenBefore: boolean }
  | { step: "failed"; message: string };

export default function UploadPage() {
  const [state, setState] = useState<State>({ step: "idle" });
  const [dragging, setDragging] = useState(false);
  const busy = state.step === "reading";

  async function upload(file: File | undefined) {
    if (!file || busy) return;
    setState({ step: "reading", name: file.name });
    const body = new FormData();
    body.append("file", file);
    try {
      const response = await apiFetch(`${API_URL}/invoices`, { method: "POST", body });
      const invoice = (await response.json()) as Invoice;
      // 201 means saved just now. 200 means this exact file was already there.
      setState({ step: "done", invoice, seenBefore: response.status === 200 });
    } catch (error) {
      setState({ step: "failed", message: (error as Error).message });
    }
  }

  async function trySample(name: string) {
    try {
      const response = await fetch(`/samples/${name}`);
      if (!response.ok) throw new Error("The sample could not be loaded.");
      await upload(new File([await response.blob()], name, { type: "application/pdf" }));
    } catch (error) {
      setState({ step: "failed", message: (error as Error).message });
    }
  }

  return (
    <div className="band space-y-4">
      <h1 className="text-2xl font-semibold">Upload an invoice</h1>
      <p className="text-sm text-gray-500">
        The free model hosts may keep what they receive. Upload public or made-up invoices only,
        never confidential ones. Only this browser can see your uploads, and they are deleted after
        24 hours. Everyone shares one small quota, so uploads and questions are limited each day.
      </p>
      <label
        className={`block cursor-pointer rounded-lg border-2 border-dashed p-8 text-center text-sm ${
          dragging ? "border-blue-500 bg-blue-500/10" : "border-gray-500/40"
        }`}
        onDragOver={(event) => {
          event.preventDefault(); // without this the browser opens the file instead
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          upload(event.dataTransfer.files[0]);
        }}
      >
        {busy ? `Reading ${state.name}…` : "Drop a PDF, JPEG or PNG here, or click to choose one"}
        <span className="mt-1 block text-gray-500">Up to 10 MB and 5 pages</span>
        <input
          type="file"
          className="sr-only"
          accept="application/pdf,image/jpeg,image/png"
          disabled={busy}
          onChange={(event) => {
            upload(event.target.files?.[0]);
            event.target.value = ""; // so choosing the same file again still counts
          }}
        />
      </label>

      <div className="space-y-2 text-sm">
        <p>No invoice to hand? Try this sample. Its result is saved, so it uses no model request.</p>
        <ul className="flex flex-wrap gap-2">
          {SAMPLES.map(({ file, label }) => (
            <li key={file} className="flex items-center gap-1">
              <button className="btn-quiet" disabled={busy} onClick={() => trySample(file)}>
                {label}
              </button>
              <a href={`/samples/${file}`} className="underline" target="_blank">
                PDF
              </a>
            </li>
          ))}
        </ul>
      </div>

      {state.step === "failed" && <p className="error-box">{state.message}</p>}
      {state.step === "done" && (
        <>
          <p className="text-sm">
            {state.invoice.is_demo
              ? "This is a sample, so the result was saved earlier and no model request was used. "
              : state.seenBefore
                ? "This file was uploaded before, so no model request was used. "
                : "Saved. "}
            <Link href={`/invoices/${state.invoice.id}`} className="underline">
              {state.invoice.is_demo ? "Open it" : "Open or correct it"}
            </Link>
          </p>
          <InvoiceView invoice={state.invoice} />
        </>
      )}
    </div>
  );
}
