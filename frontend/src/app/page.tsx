/**
 * The landing page. It is static, so it shows while the API is still asleep.
 * The numbers are the ones in the README; change them only after a new measured run.
 */

import Link from "next/link";

import { HeroDrawing } from "@/components/hero-drawing";
import { ScoreDrawing } from "@/components/score-drawing";
import { AskDrawing, CheckDrawing, ReadDrawing } from "@/components/step-drawings";
import { Eyebrow, Marks } from "@/components/ui";

const STEPS = [
  {
    name: "Read",
    title: "A model reads the page",
    text: "Text is pulled from digital PDFs on the server. Scans and photos go to the model as images. The reply must match a fixed schema or it is rejected.",
    Drawing: ReadDrawing,
  },
  {
    name: "Check",
    title: "Code checks the sum",
    text: "Subtotal, tax and other charges must add up to the total within ₹1. A mismatch or a likely duplicate waits for a person. The model is not asked again.",
    Drawing: CheckDrawing,
  },
  {
    name: "Ask",
    title: "You ask in plain words",
    text: "The model picks one of three fixed, read-only queries and the answer streams back, showing which one ran. It never writes SQL.",
    Drawing: AskDrawing,
  },
];

const BY_TYPE = [
  { label: "Digital PDF, generated", correct: 10 },
  { label: "Made-up scan or photo", correct: 9 },
  { label: "Real pharmacy invoice", correct: 6 },
];

const STATS = [
  { value: "4.2 s", label: "Median time per invoice" },
  { value: "7.9 s", label: "95th percentile" },
  { value: "$0", label: "Charged, on a free model" },
  { value: "2 of 5", label: "Wrong invoices the sum check caught" },
];

const LIMITS = [
  ["A passing sum is not proof", "A wrong tax amount can still add up. The check flagged none of the 25 correct invoices, but it missed 3 of the 5 wrong ones."],
  ["The test set is small", "With 30 invoices, one of them moves the score by 3.3 points. The digital PDFs are generated here, so they are easier than real ones."],
  ["One kind of real bill", "All the real invoices went to one chemist in Surat. They say little about other businesses."],
  ["A shared, free quota", "50 model requests a day for everyone together, so uploads and questions are limited for each visitor."],
  ["Images lean on one model", "Only the default model has read an image successfully. If it is down, scans and photos may fail."],
  ["A sleepy free server", "After 15 idle minutes the API sleeps, and takes about a minute to wake."],
];

export default function LandingPage() {
  return (
    <>
      <div aria-hidden className="h-8 border-b border-line sm:h-14" />

      <section className="relative grid border-b border-line lg:grid-cols-2">
        <Marks />
        <div className="band flex flex-col justify-center gap-7 border-line lg:border-r lg:py-16">
          <Eyebrow>GST invoices, read and checked</Eyebrow>
          <h1 className="text-[2.6rem] leading-[0.96] font-semibold tracking-tight min-[420px]:text-6xl sm:text-7xl lg:text-6xl xl:text-[4.6rem]">
            Read every bill. <span className="block text-coral">Trust the total.</span>
          </h1>
          <p className="max-w-md text-muted sm:text-lg">
            Drop in a GST invoice. A language model reads the fields, plain code checks the arithmetic, and you ask
            about your spending in your own words.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link href="/upload" className="btn">
              Try it <span aria-hidden>›</span>
            </Link>
            <Link href="/chat" className="btn-quiet">
              Ask a sample question
            </Link>
          </div>
          <p className="label">No sign-up. Use public or made-up invoices only.</p>
        </div>
        <div className="band flex flex-col gap-4 border-t border-line lg:border-t-0">
          <p className="label">From paper to rows</p>
          <HeroDrawing />
          <ol className="label grid grid-cols-3 border border-line text-center">
            {["Invoice", "Check", "Database"].map((name, i) => (
              <li key={name} className="border-line py-2 not-first:border-l">
                <span className="text-coral">{i + 1}</span> {name}
              </li>
            ))}
          </ol>
        </div>
      </section>

      <Heading eyebrow="How it works" title="Three steps." accent="Only two use a model.">
        The arithmetic is never left to the model. Python does the checking and Postgres does the adding.
      </Heading>
      <section className="relative grid border-b border-line md:grid-cols-3">
        <Marks />
        {STEPS.map(({ name, title, text, Drawing }, i) => (
          <article key={name} className="band flex flex-col gap-4 border-line not-first:border-t md:not-first:border-t-0 md:not-first:border-l">
            <p className="label">
              <span className="text-coral">0{i + 1}</span> / {name}
            </p>
            <Drawing />
            <h3 className="mt-auto text-xl font-semibold">{title}</h3>
            <p className="text-sm text-muted">{text}</p>
          </article>
        ))}
      </section>

      <Heading eyebrow="Measured, not claimed" title="25 of 30 invoices" accent="fully correct.">
        One wrong field makes the whole invoice wrong. The prompt was tuned on 10 other invoices and not changed during
        the test. Measured on 30 Dec 2026 with prompt extract-2 on the default free model, with no backups.
      </Heading>
      <section className="relative border-b border-line">
        <Marks />
        <div className="grid lg:grid-cols-[2fr_3fr]">
          <div className="band flex flex-col justify-center gap-3 border-b border-line bg-coral/5 lg:border-r lg:border-b-0">
            <p className="text-7xl font-semibold tracking-tight text-coral sm:text-8xl">83.3%</p>
            <p className="label">Strict accuracy on 30 test invoices</p>
          </div>
          <ul>
            {BY_TYPE.map(({ label, correct }) => (
              <li
                key={label}
                className="grid grid-cols-[1fr_auto] items-center gap-x-6 gap-y-2 border-line px-5 py-5 not-first:border-t sm:grid-cols-[12rem_1fr_auto] sm:px-10"
              >
                <span className="text-sm">{label}</span>
                <span className="order-last col-span-2 max-w-sm sm:order-none sm:col-span-1">
                  <ScoreDrawing correct={correct} total={10} />
                </span>
                <span className="font-mono text-sm">{correct}/10</span>
              </li>
            ))}
          </ul>
        </div>
        <dl className="grid grid-cols-2 border-t border-line lg:grid-cols-4">
          {STATS.map(({ value, label }) => (
            <div key={label} className="flex flex-col-reverse justify-end gap-2 border-line px-5 py-6 not-first:border-l max-lg:nth-3:border-l-0 max-lg:nth-[n+3]:border-t sm:px-10">
              <dt className="label">{label}</dt>
              <dd className="text-3xl font-semibold">{value}</dd>
            </div>
          ))}
        </dl>
      </section>

      <Heading eyebrow="Known limits" title="What it gets wrong," accent="said plainly.">
        A portfolio project on free models. Here is where not to trust it.
      </Heading>
      <section className="relative border-b border-line">
        <Marks />
        <ul className="grid gap-px bg-line sm:grid-cols-2 lg:grid-cols-3">
          {LIMITS.map(([title, text]) => (
            <li key={title} className="space-y-2 bg-ink px-5 py-7 sm:px-10">
              <span aria-hidden className="block size-1.5 bg-coral" />
              <h3 className="font-semibold">{title}</h3>
              <p className="text-sm text-muted">{text}</p>
            </li>
          ))}
        </ul>
      </section>

      <div aria-hidden className="h-8 border-b border-line sm:h-14" />
      <section className="relative">
        <Marks />
        <div className="band flex flex-col items-start gap-6 sm:py-16">
          <Eyebrow>Try it</Eyebrow>
          <h2 className="text-4xl leading-none font-semibold tracking-tight sm:text-6xl">
            No invoice to hand? <span className="block text-coral">Use one of ours.</span>
          </h2>
          <p className="max-w-lg text-muted">
            Five made-up samples come with saved results, and so do a few questions about them. Neither uses any of the
            shared quota.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link href="/upload" className="btn">
              Upload an invoice <span aria-hidden>›</span>
            </Link>
            <Link href="/invoices" className="btn-quiet">
              See the sample invoices
            </Link>
          </div>
        </div>
      </section>
    </>
  );
}

function Heading({
  eyebrow,
  title,
  accent,
  children,
}: {
  eyebrow: string;
  title: string;
  accent: string;
  children: React.ReactNode;
}) {
  return (
    <div className="grid items-end gap-5 border-b border-line px-5 pt-16 pb-8 sm:px-10 sm:pt-24 lg:grid-cols-[3fr_2fr]">
      <div className="space-y-4">
        <Eyebrow>{eyebrow}</Eyebrow>
        <h2 className="text-4xl leading-none font-semibold tracking-tight sm:text-5xl">
          {title} <span className="block text-coral">{accent}</span>
        </h2>
      </div>
      <p className="max-w-md text-sm text-muted">{children}</p>
    </div>
  );
}
