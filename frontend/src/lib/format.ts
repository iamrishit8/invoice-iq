/** How values are shown. Numbers stay strings: Intl formats them without using floats. */

export const EMPTY = "—";

export function formatMoney(value: string | null, currency: string | null = null): string {
  if (value === null) return EMPTY;
  const style: Intl.NumberFormatOptions = currency
    ? { style: "currency", currency }
    : { minimumFractionDigits: 2, maximumFractionDigits: 2 };
  return new Intl.NumberFormat("en-IN", style).format(value as `${number}`);
}

/** Quantities and rates, without the column's trailing zeros: "4.000" is shown as "4". */
export function formatNumber(value: string | null): string {
  if (value === null) return EMPTY;
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: 4 }).format(value as `${number}`);
}

const REASONS: Record<string, string> = {
  total_mismatch: "Subtotal + tax + other charges does not match the total",
  possible_duplicate: "Another invoice has this vendor and number",
};

export function describeReason(reason: string): string {
  if (reason.startsWith("missing_")) {
    return `Missing ${reason.slice("missing_".length).replaceAll("_", " ")}`;
  }
  return REASONS[reason] ?? reason;
}

/** Call costs are fractions of a cent, so they need more decimals than invoice money. */
export function formatCost(value: string | null): string {
  if (value === null) return EMPTY;
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 6,
  }).format(value as `${number}`);
}
