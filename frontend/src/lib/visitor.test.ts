import assert from "node:assert/strict";
import { test } from "node:test";

import { visitorId } from "./visitor.ts";

test("makes one ID and keeps using it", () => {
  const saved = new Map<string, string>();
  const store = {
    getItem: (key: string) => saved.get(key) ?? null,
    setItem: (key: string, value: string) => void saved.set(key, value),
  };
  let made = 0;
  const create = () => `id-${++made}`;

  assert.equal(visitorId(store, create), "id-1");
  assert.equal(visitorId(store, create), "id-1");
});
