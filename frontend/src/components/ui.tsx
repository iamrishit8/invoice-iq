/** The pieces every page is built from. */

/** A small square where two grid lines meet. The parent needs `relative`. */
export function Marks() {
  return ["-top-[3px] -left-[3.5px]", "-top-[3px] -right-[3.5px]", "-bottom-[3px] -left-[3.5px]", "-right-[3.5px] -bottom-[3px]"].map(
    (place) => <span key={place} aria-hidden className={`absolute z-10 size-1.5 bg-coral ${place}`} />,
  );
}

export function Eyebrow({ children }: { children: React.ReactNode }) {
  return (
    <p className="label flex items-center gap-3">
      <span aria-hidden className="size-1.5 shrink-0 bg-paper" />
      {children}
    </p>
  );
}

export function Loading() {
  return (
    <p role="status" className="band label flex items-center gap-3">
      <span aria-hidden className="size-1.5 bg-coral motion-safe:animate-pulse" />
      Loading…
    </p>
  );
}

/** The top band of an app page: label, two-tone headline and an optional note or action. */
export function PageHead({
  eyebrow,
  title,
  accent,
  children,
}: {
  eyebrow: string;
  title: string;
  accent: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="relative border-b border-line">
      <Marks />
      <div className="band grid items-end gap-5 lg:grid-cols-[1fr_1fr]">
        <div className="space-y-4">
          <Eyebrow>{eyebrow}</Eyebrow>
          <h1 className="text-[2.6rem] leading-[0.98] font-semibold tracking-tight sm:text-6xl">
            {title} <span className="block text-coral">{accent}</span>
          </h1>
        </div>
        {children && <div className="max-w-md space-y-3 text-sm text-muted lg:justify-self-end">{children}</div>}
      </div>
    </div>
  );
}
