"""Turns chat events into Server-Sent Events in the format the AI SDK's useChat reads.

Format: https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol
"""

import json
import logging
from collections.abc import AsyncIterator

from app.chat import ChatEvent, NewStep, ToolFinished, ToolStarted
from app.llm import LLMError, TextDelta

HEADERS = {
    "x-vercel-ai-ui-message-stream": "v1",
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",  # stops a proxy holding the events back until the end
}

log = logging.getLogger(__name__)


def _event(kind: str, **fields: object) -> str:
    return f"data: {json.dumps({'type': kind, **fields})}\n\n"


async def ui_message_stream(events: AsyncIterator[ChatEvent]) -> AsyncIterator[str]:
    text_id: str | None = None  # set while a text part is open
    texts = 0
    in_step = False
    yield _event("start")
    try:
        async for event in events:
            if isinstance(event, TextDelta):
                if text_id is None:
                    texts += 1
                    text_id = f"text-{texts}"
                    yield _event("text-start", id=text_id)
                yield _event("text-delta", id=text_id, delta=event.text)
                continue
            if text_id is not None:
                yield _event("text-end", id=text_id)
                text_id = None
            if isinstance(event, NewStep):
                if in_step:
                    yield _event("finish-step")
                yield _event("start-step")
                in_step = True
            elif isinstance(event, ToolStarted):
                yield _event(
                    "tool-input-available",
                    toolCallId=event.call_id,
                    toolName=event.name,
                    input=event.arguments,
                )
            elif isinstance(event, ToolFinished):
                yield _event("tool-output-available", toolCallId=event.call_id, output=event.output)
        if text_id is not None:
            yield _event("text-end", id=text_id)
        if in_step:
            yield _event("finish-step")
        yield _event("finish")
    except LLMError as error:
        yield _event("error", errorText=str(error))
    except Exception as error:
        # The response has started, so this cannot become a 500. Log the type only:
        # the message could contain invoice text.
        log.error("chat failed: %s", type(error).__name__)
        yield _event("error", errorText="Something went wrong. Please try again.")
    yield "data: [DONE]\n\n"
