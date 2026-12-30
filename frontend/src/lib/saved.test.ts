import assert from "node:assert/strict";
import { test } from "node:test";

import { SAVED_ANSWERS, savedMessages } from "./saved.ts";

test("every saved answer ran a tool and ends with text", () => {
  assert.ok(SAVED_ANSWERS.length > 0);
  for (const answer of SAVED_ANSWERS) {
    assert.ok(answer.parts.some((part) => part.type === "tool"), answer.question);
    const last = answer.parts.at(-1);
    assert.ok(last?.type === "text" && last.text.trim(), answer.question);
  }
});

test("a replay is a question and a labelled answer showing the tools", () => {
  const [question, answer] = savedMessages(SAVED_ANSWERS[0], "a");

  assert.equal(question.role, "user");
  assert.deepEqual(question.parts, [{ type: "text", text: SAVED_ANSWERS[0].question }]);
  assert.equal(answer.role, "assistant");
  assert.deepEqual(answer.metadata, { savedOn: SAVED_ANSWERS[0].recordedOn });
  assert.ok(answer.parts.some((part) => part.type === "dynamic-tool"));
  assert.notEqual(savedMessages(SAVED_ANSWERS[0], "b")[1].id, answer.id);
});
