"use client";

import { useChat } from "@ai-sdk/react";
import { DefaultChatTransport, getToolName, isToolUIPart, type UIMessage } from "ai";
import { useState } from "react";

import { API_URL, apiFetch } from "@/lib/api";

// FastAPI runs the tool loop, so the SDK is only used to read the stream.
const transport = new DefaultChatTransport({
  api: `${API_URL}/chat`,
  // apiFetch adds the access code and turns a failed response into a readable error.
  fetch: (input, init) => apiFetch(String(input), init),
});

const EXAMPLES = [
  "How much did we spend in December 2025?",
  "Which vendors did we pay the most?",
  "Which invoices need review?",
];

export default function ChatPage() {
  const { messages, sendMessage, status, stop, error } = useChat({ transport });
  const [input, setInput] = useState("");
  const busy = status === "submitted" || status === "streaming";

  function ask(text: string) {
    if (busy || !text.trim()) return;
    sendMessage({ text });
    setInput("");
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Ask about your invoices</h1>
      {messages.length === 0 && (
        <div className="flex flex-wrap gap-2">
          {EXAMPLES.map((example) => (
            <button key={example} className="btn-quiet" onClick={() => ask(example)}>
              {example}
            </button>
          ))}
        </div>
      )}

      <div className="space-y-4" aria-live="polite">
        {messages.map((message) => (
          <Message key={message.id} message={message} />
        ))}
        {status === "submitted" && <p className="text-sm text-gray-500">Thinking…</p>}
        {error && <p className="error-box">{error.message}</p>}
      </div>

      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          ask(input);
        }}
      >
        <input
          className="field"
          aria-label="Your question"
          placeholder="Ask a question"
          maxLength={2000}
          value={input}
          onChange={(event) => setInput(event.target.value)}
        />
        {busy ? (
          <button type="button" className="btn-quiet" onClick={() => stop()}>
            Stop
          </button>
        ) : (
          <button className="btn" disabled={!input.trim()}>
            Send
          </button>
        )}
      </form>
    </div>
  );
}

function Message({ message }: { message: UIMessage }) {
  const mine = message.role === "user";

  return (
    <div className={mine ? "ml-auto w-fit max-w-[85%] rounded-lg bg-blue-500/15 px-3 py-2" : ""}>
      {message.parts.map((part, index) => {
        if (part.type === "text") {
          // Plain text on purpose: no HTML or Markdown from a model that has read invoices.
          return (
            <p key={index} className="whitespace-pre-wrap">
              {part.text}
            </p>
          );
        }
        if (isToolUIPart(part)) {
          const running = part.state !== "output-available";
          return (
            <details key={index} className="mb-2 rounded-md border border-gray-500/40 text-xs">
              <summary className="cursor-pointer px-2 py-1">
                {running ? "Running" : "Ran"} <code>{getToolName(part)}</code>
              </summary>
              <pre className="max-h-64 overflow-auto border-t border-gray-500/40 p-2">
                {JSON.stringify({ arguments: part.input, result: part.output }, null, 2)}
              </pre>
            </details>
          );
        }
        return null;
      })}
    </div>
  );
}
