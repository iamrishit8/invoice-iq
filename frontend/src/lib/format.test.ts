import assert from "node:assert/strict";
import { test } from "node:test";

import { describeReason, formatCost, formatMoney, formatNumber } from "./format.ts";

test("money is grouped the Indian way", () => {
  assert.equal(formatMoney("123456.50", "INR"), "₹1,23,456.50");
});

test("a large amount keeps every paisa", () => {
  // As a float this would be 999999999999.99 only by luck: the string is never converted.
  assert.equal(formatMoney("999999999999.99"), "9,99,99,99,99,999.99");
});

test("a missing value is not shown as zero", () => {
  assert.equal(formatMoney(null, "INR"), "—");
});

test("trailing zeros are dropped from quantities", () => {
  assert.equal(formatNumber("4.000"), "4");
  assert.equal(formatNumber("12.5000"), "12.5");
});

test("review reasons read as sentences", () => {
  assert.equal(describeReason("missing_invoice_date"), "Missing invoice date");
  assert.match(describeReason("total_mismatch"), /does not match the total/);
});

test("a zero cost from the database reads as zero", () => {
  // numeric(12, 8) zero arrives as "0E-8".
  assert.equal(formatCost("0E-8"), "$0.00");
  assert.equal(formatCost("0.000123"), "$0.000123");
});
