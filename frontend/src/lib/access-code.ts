/** The owner's access code, if they have entered one, kept in localStorage. */

const KEY = "invoiceiq.accessCode";
const listeners = new Set<() => void>();

export const accessCode = {
  get: (): string | null => window.localStorage.getItem(KEY),
  set(code: string | null): void {
    if (code === null) window.localStorage.removeItem(KEY);
    else window.localStorage.setItem(KEY, code);
    listeners.forEach((listener) => listener());
  },
  subscribe(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
};
