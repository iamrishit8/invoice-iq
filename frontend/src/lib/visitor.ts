/** A random ID for this browser. The API shows it only its own uploads and the samples. */

const KEY = "invoiceiq.visitorId";

type Store = Pick<Storage, "getItem" | "setItem">;

export function visitorId(store: Store, create: () => string = () => crypto.randomUUID()): string {
  let id = store.getItem(KEY);
  if (!id) {
    id = create();
    store.setItem(KEY, id);
  }
  return id;
}
