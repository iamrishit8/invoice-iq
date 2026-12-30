"use client";

import { useChat } from "@ai-sdk/react";
import { DefaultChatTransport, getToolName, isToolUIPart, type UIMessage } from "ai";
import { useState } from "react";

import { API_URL, apiFetch } from "@/lib/api";
import { SAVED_ANSWERS, savedMessages, type SavedAnswer, type SavedMetadata } from "@/lib/saved";

// FastAPI runs the tool loop, so the SDK is only used to read the stream.
const transport = new DefaultChatTransport({
  api: `${API_URL}/chat`,
  // apiFetch adds the access code and turns a failed response into a readable error.
  fetch: (input, init) => apiFetch(String(input), init),
});

export default function ChatPage() {
  const { messages, setMessages, sendMessage, status, stop, error, clearError } = useChat({
    transport,
  });
  const [input, setInput] = useState("");
  const busy = status === "submitted" || status === "streaming";

  function ask(text: string) {
    if (busy || !text.trim()) return;
    sendMessage({ text });
    setInput("");
  }

  // Shown from the saved copy: nothing is sent, so it works with no quota and the server asleep.
  function replay(answer: SavedAnswer) {
    clearError();
    setMessages((current) => [...current, ...savedMessages(answer, crypto.randomUUID())]);
  }

  return (
    <div className="band space-y-4">
      <h1 className="text-2xl font-semibold">Ask about your invoices</h1>
      <div className="space-y-2">
        <p className="text-sm text-gray-500">
          Suggested questions about the sample invoices. Their answers are saved, so they use no
          quota.
        </p>
        <div className="flex flex-wrap gap-2">
          {SAVED_ANSWERS.map((answer) => (
            <button
              key={answer.question}
              className="btn-quiet"
              disabled={busy}
              onClick={() => replay(answer)}
            >
              {answer.question}
            </button>
          ))}
        </div>
      </div>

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
  const saved = (message.metadata as SavedMetadata | undefined)?.savedOn;

  return (
    <div className={mine ? "ml-auto w-fit max-w-[85%] rounded-lg bg-blue-500/15 px-3 py-2" : ""}>
      {saved && (
        <p className="mb-1 text-xs font-semibold text-gray-500">
          Saved answer, recorded on {saved} over the sample invoices only. No model was asked.
        </p>
      )}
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
