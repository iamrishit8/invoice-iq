import { describeReason } from "@/lib/format";
import type { Status } from "@/lib/types";

const LABELS: Record<Status, [string, string]> = {
  ok: ["OK", "border-ok/50 text-ok"],
  needs_review: ["Needs review", "border-warn/60 bg-warn/10 text-warn"],
  reviewed: ["Reviewed", "border-line-strong text-paper"],
};

export function StatusBadge({ status }: { status: Status }) {
  const [label, colour] = LABELS[status];
  return (
    <span className={`inline-flex items-center gap-2 border px-2 py-1 font-mono text-[0.625rem] tracking-[0.1em] whitespace-nowrap uppercase ${colour}`}>
      <span aria-hidden className="size-1 bg-current" />
      {label}
    </span>
  );
}

export function ReviewReasons({ reasons }: { reasons: string[] }) {
  if (reasons.length === 0) return null;
  return (
    <ul className="list-[square] border border-l-4 border-warn/60 bg-warn/10 py-3 pr-4 pl-9 text-sm marker:text-warn">
      {reasons.map((reason) => (
        <li key={reason}>{describeReason(reason)}</li>
      ))}
    </ul>
  );
}
