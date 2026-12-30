/** Every call to FastAPI goes through here, so headers and errors are handled once. */

import { accessCode } from "./access-code";
import { errorMessage } from "./errors";
import { visitorId } from "./visitor";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const ACCESS_HEADER = "X-Access-Code";

export async function apiFetch(url: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  // Only the owner has a code. Everyone else sends none.
  const code = accessCode.get();
  if (code && !headers.has(ACCESS_HEADER)) headers.set(ACCESS_HEADER, code);
  headers.set("X-Visitor-Id", visitorId(window.localStorage));

  let response: Response;
  try {
    response = await fetch(url, { ...init, headers });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new Error("Cannot reach the server. Is the API running?");
  }
  // The stored code stopped working, so go back to being a visitor.
  if (response.status === 401) accessCode.set(null);
  if (!response.ok) {
    throw new Error(errorMessage(await response.json().catch(() => null), response.status));
  }
  return response;
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(`${API_URL}${path}`, init);
  return (await response.json()) as T;
}
