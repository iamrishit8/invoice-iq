/** The text to show for a failed API response. FastAPI puts it in `detail`. */
export function errorMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  // Validation errors arrive as a list, one entry per bad field.
  if (Array.isArray(detail)) {
    return detail
      .map((e: { loc: (string | number)[]; msg: string }) => `${e.loc.slice(1).join(" ")}: ${e.msg}`)
      .join("; ");
  }
  return `The server answered with status ${status}.`;
}
