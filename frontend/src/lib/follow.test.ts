import assert from "node:assert/strict";
import { test } from "node:test";

import { atBottom, scrollNeeded } from "./follow.ts";

test("follows a reader at or near the end, not one who scrolled up", () => {
  assert.equal(atBottom(500, 800), true);
  assert.equal(atBottom(900, 800), true);
  assert.equal(atBottom(1300, 800), false);
});

test("scrolls only as far as the hidden part, and never up", () => {
  assert.equal(scrollNeeded(860, 800), 60);
  assert.equal(scrollNeeded(500, 800), 0);
});
