import { describeReason } from "@/lib/format";
import type { Status } from "@/lib/types";

const LABELS: Record<Status, [string, string]> = {
  ok: ["OK", "bg-green-500/15"],
  needs_review: ["Needs review", "bg-amber-500/25"],
  reviewed: ["Reviewed", "bg-blue-500/15"],
};

export function StatusBadge({ status }: { status: Status }) {
  const [label, colour] = LABELS[status];
  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap ${colour}`}>
      {label}
    </span>
  );
}

export function ReviewReasons({ reasons }: { reasons: string[] }) {
  if (reasons.length === 0) return null;
  return (
    <ul className="list-disc rounded-md border border-amber-500/50 bg-amber-500/10 py-2 pr-3 pl-7 text-sm">
      {reasons.map((reason) => (
        <li key={reason}>{describeReason(reason)}</li>
      ))}
    </ul>
  );
}
