/**
 * The suggested questions. Their answers were recorded from real runs over the sample invoices
 * (backend/evals/record_answers.py), and are replayed here without the API or a model.
 */

import type { UIMessage } from "ai";

import answers from "./saved-answers.json" with { type: "json" };

type SavedPart =
  | { type: "text"; text: string }
  | { type: "tool"; name: string; input: unknown; output: unknown };

export interface SavedAnswer {
  question: string;
  recordedOn: string;
  parts: SavedPart[];
}

export const SAVED_ANSWERS = answers as SavedAnswer[];

/** Marks a replayed answer, so the page can label it. */
export interface SavedMetadata {
  savedOn: string;
}

/** The question and its answer as two chat messages. `id` must differ on every replay. */
export function savedMessages(answer: SavedAnswer, id: string): UIMessage[] {
  const parts: UIMessage["parts"] = answer.parts.map((part, index) =>
    part.type === "text"
      ? { type: "text", text: part.text }
      : {
          type: "dynamic-tool",
          toolName: part.name,
          toolCallId: `${id}-${index}`,
          state: "output-available",
          input: part.input,
          output: part.output,
        },
  );
  const metadata: SavedMetadata = { savedOn: answer.recordedOn };
  return [
    { id: `${id}-question`, role: "user", parts: [{ type: "text", text: answer.question }] },
    { id: `${id}-answer`, role: "assistant", parts, metadata },
  ];
}
