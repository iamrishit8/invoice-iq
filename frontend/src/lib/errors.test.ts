import assert from "node:assert/strict";
import { test } from "node:test";

import { errorMessage } from "./errors.ts";

test("shows the server's own message", () => {
  assert.equal(errorMessage({ detail: "Wrong access code." }, 401), "Wrong access code.");
});

test("names the field in a validation error", () => {
  const body = { detail: [{ loc: ["body", "total"], msg: "Input should be a valid decimal" }] };

  assert.equal(errorMessage(body, 422), "total: Input should be a valid decimal");
});

test("falls back to the status when there is no detail", () => {
  assert.equal(errorMessage(null, 500), "The server answered with status 500.");
});
