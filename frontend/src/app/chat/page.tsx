"use client";

import { useChat } from "@ai-sdk/react";
import { DefaultChatTransport, getToolName, isToolUIPart, type UIMessage } from "ai";
import { useEffect, useRef, useState } from "react";

import { AskDrawing } from "@/components/step-drawings";
import { Eyebrow, Marks, PageHead } from "@/components/ui";
import { API_URL, apiFetch } from "@/lib/api";
import { atBottom, scrollNeeded } from "@/lib/follow";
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

  const end = useRef<HTMLDivElement>(null);
  const form = useRef<HTMLFormElement>(null);
  // Judged on each scroll, so it says where the reader was before new text made the page longer.
  const follow = useRef(true);
  // The input box is stuck to the bottom of the window and covers whatever is behind it.
  const position = () =>
    [end.current!.getBoundingClientRect().bottom, window.innerHeight - form.current!.offsetHeight] as const;

  useEffect(() => {
    const judge = () => {
      follow.current = atBottom(...position());
    };
    window.addEventListener("scroll", judge, { passive: true });
    return () => window.removeEventListener("scroll", judge);
  }, []);

  useEffect(() => {
    if (follow.current && messages.length) window.scrollBy(0, scrollNeeded(...position()));
  }, [messages, status, error]);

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
    <>
      <PageHead eyebrow="Chat" title="Ask your invoices." accent="See what ran.">
        <p>
          The model picks one of three fixed, read-only queries. The answer streams back with the query and its result,
          so you can check the figures.
        </p>
      </PageHead>

      <div className="relative grid grow lg:grid-cols-[1fr_2fr]">
        <Marks />
        <aside className="border-line max-lg:border-b lg:border-r">
          <div className="band space-y-3 !py-6">
            <Eyebrow>Suggested</Eyebrow>
            <p className="text-sm text-muted">
              Questions about the sample invoices. Their answers are saved, so they use no quota.
            </p>
          </div>
          <ul>
            {SAVED_ANSWERS.map((answer) => (
              <li key={answer.question} className="border-t border-line last:border-b">
                <button
                  className="flex w-full cursor-pointer items-center justify-between gap-4 px-5 py-3 text-left text-sm font-semibold -outline-offset-2 hover:bg-raised hover:text-coral disabled:cursor-default disabled:opacity-40 sm:px-10"
                  disabled={busy}
                  onClick={() => replay(answer)}
                >
                  {answer.question} <span aria-hidden>›</span>
                </button>
              </li>
            ))}
          </ul>
        </aside>

        <div className="flex min-h-[28rem] min-w-0 flex-col">
          <div className="band grow space-y-6" aria-live="polite">
            {messages.length === 0 && !error && (
              <div className="flex h-full flex-col items-center justify-center gap-4 text-center">
                <AskDrawing />
                <p className="label">Pick a question or type your own</p>
              </div>
            )}
            {messages.map((message) => (
              <Message key={message.id} message={message} live={busy && message === messages.at(-1)} />
            ))}
            {status === "submitted" && (
              <p className="label flex items-center gap-3">
                <span aria-hidden className="size-1.5 bg-coral motion-safe:animate-pulse" />
                Thinking…
              </p>
            )}
            {error && <p className="error-box">{error.message}</p>}
            <div ref={end} />
          </div>

          <form
            ref={form}
            className="sticky bottom-0 flex gap-2 border-t border-line bg-ink px-5 py-4 sm:px-10"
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
                Send <span aria-hidden>›</span>
              </button>
            )}
          </form>
        </div>
      </div>
    </>
  );
}

function Message({ message, live }: { message: UIMessage; live: boolean }) {
  const mine = message.role === "user";
  const saved = (message.metadata as SavedMetadata | undefined)?.savedOn;

  return (
    <div
      className={
        mine
          ? "ml-auto w-fit max-w-[85%] border border-coral/50 bg-coral/10 px-4 py-2.5 text-sm font-semibold"
          : "min-w-0 space-y-3"
      }
    >
      {!mine && <Eyebrow>InvoiceIQ</Eyebrow>}
      {saved && (
        <p className="border-l-2 border-coral pl-3 text-xs font-semibold text-muted">
          Saved answer, recorded on {saved} over the sample invoices only. No model was asked.
        </p>
      )}
      {message.parts.map((part, index) => {
        if (part.type === "text") {
          // Plain text on purpose: no HTML or Markdown from a model that has read invoices.
          return (
            <p key={index} className="leading-relaxed break-words whitespace-pre-wrap">
              {part.text}
            </p>
          );
        }
        if (isToolUIPart(part)) {
          // A tool with no result is only still running while its answer is arriving.
          const label = part.state === "output-available" ? "Ran" : live ? "Running" : "Did not finish";
          return (
            <details key={index} className="border border-line bg-panel text-xs">
              <summary className="cursor-pointer px-3 py-2 -outline-offset-2 hover:text-coral">
                {label} <code className="font-mono text-coral">{getToolName(part)}</code>
              </summary>
              <pre className="max-h-64 overflow-auto border-t border-line p-3 font-mono text-[0.6875rem] leading-relaxed text-muted">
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
