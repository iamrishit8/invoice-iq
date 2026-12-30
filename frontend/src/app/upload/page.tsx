"use client";

import Link from "next/link";
import { useState } from "react";

import { Box } from "@/components/box";
import { InvoiceView } from "@/components/invoice-view";
import { Eyebrow, Marks, PageHead } from "@/components/ui";
import { API_URL, apiFetch } from "@/lib/api";
import { onPlane } from "@/lib/iso";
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
    <>
      <PageHead eyebrow="Upload" title="Drop in a bill." accent="Get back rows.">
        <p>
          The free model hosts may keep what they receive. Upload public or made-up invoices only, never confidential
          ones.
        </p>
        <p>
          Only this browser can see your uploads, and they are deleted after 24 hours. Everyone shares one small quota,
          so uploads and questions are limited each day.
        </p>
      </PageHead>

      <div className="relative grid border-b border-line lg:grid-cols-[3fr_2fr]">
        <Marks />
        <div className="band flex border-line lg:border-r">
          <label
            className={`flex w-full flex-col items-center justify-center gap-3 border border-dashed px-4 py-10 text-center transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-coral ${
              dragging ? "border-coral bg-coral/10" : "border-line-strong bg-panel"
            } ${busy ? "cursor-progress" : "cursor-pointer hover:border-coral"}`}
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
            <TrayDrawing busy={busy} />
            <span className="text-lg font-semibold break-all" aria-live="polite">
              {busy ? `Reading ${state.name}…` : "Drop a PDF, JPEG or PNG here"}
            </span>
            <span className="text-sm text-muted">{busy ? "This takes a few seconds." : "or click to choose one"}</span>
            <span className="label">Up to 10 MB and 5 pages</span>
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
        </div>

        <div className="flex flex-col border-t border-line lg:border-t-0">
          <div className="band space-y-3 !py-6">
            <Eyebrow>No invoice to hand?</Eyebrow>
            <p className="text-sm text-muted">Try a sample. Its result is saved, so it uses no model request.</p>
          </div>
          <ul>
            {SAMPLES.map(({ file, label }) => (
              <li key={file} className="flex border-t border-line">
                <button
                  className="flex grow cursor-pointer items-center justify-between px-5 py-3 text-left text-sm font-semibold -outline-offset-2 hover:bg-raised hover:text-coral disabled:cursor-default disabled:opacity-40 sm:px-10"
                  disabled={busy}
                  onClick={() => trySample(file)}
                >
                  {label} <span aria-hidden>›</span>
                </button>
                <a
                  href={`/samples/${file}`}
                  className="label flex items-center border-l border-line px-5 -outline-offset-2 hover:bg-raised hover:text-coral"
                  target="_blank"
                  aria-label={`Open the ${label} sample PDF`}
                >
                  PDF
                </a>
              </li>
            ))}
          </ul>
        </div>
      </div>

      {state.step === "failed" && (
        <div className="band">
          <p role="alert" className="error-box">
            {state.message}
          </p>
        </div>
      )}
      {state.step === "done" && (
        <>
          <div className="band flex flex-wrap items-center justify-between gap-4 border-b border-line bg-panel !py-4">
            <p className="text-sm">
              {state.invoice.is_demo
                ? "This is a sample, so the result was saved earlier and no model request was used."
                : state.seenBefore
                  ? "This file was uploaded before, so no model request was used."
                  : "Saved."}
            </p>
            <Link href={`/invoices/${state.invoice.id}`} className="btn">
              {state.invoice.is_demo ? "Open it" : "Open or correct it"} <span aria-hidden>›</span>
            </Link>
          </div>
          <InvoiceView invoice={state.invoice} />
        </>
      )}
    </>
  );
}

/** A sheet hovering over a tray; it bobs faster while a file is being read. */
function TrayDrawing({ busy }: { busy: boolean }) {
  return (
    <svg viewBox="-80 -52 160 128" className="h-28 w-36" aria-hidden>
      <Box at={[-4, -4, 0]} size={[68, 76, 8]} tone="dim" />
      <g className="float" style={busy ? { animationDuration: "0.6s" } : undefined}>
        <Box at={[6, 4, 34]} size={[48, 60, 4]} tone="paper" />
        <g transform={onPlane(38)} fill="#4a4f5a">
          <rect x="12" y="10" width="20" height="5" fill="#14171d" />
          <rect x="12" y="23" width="36" height="4" />
          <rect x="12" y="33" width="28" height="4" />
          <rect x="30" y="47" width="18" height="10" fill="var(--color-coral)" />
        </g>
      </g>
    </svg>
  );
}
