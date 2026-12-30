import assert from "node:assert/strict";
import { test } from "node:test";

import { boxFaces, point } from "./iso.ts";

test("height moves a point straight up", () => {
  assert.equal(point(10, 10, 0), "0.0,10.0");
  assert.equal(point(10, 10, 4), "0.0,6.0");
});

test("the faces of a box share their edges", () => {
  const { top, left, right } = boxFaces(0, 0, 0, 10, 10, 10);
  const front = point(10, 10, 10);
  for (const face of [top, left, right]) assert.ok(face.includes(front));
});
