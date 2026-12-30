"""The only file that talks to OpenRouter. Every attempt is logged to llm_calls."""

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from uuid import UUID

import anyio
import httpx
from openai import APIConnectionError, APIError, APIStatusError, APITimeoutError, AsyncOpenAI
from pydantic import ValidationError

from app.db import CallRecord

BASE_URL = "https://openrouter.ai/api/v1"
TIMEOUT_SECONDS = 90
MAX_OUTPUT_TOKENS = 4000
REST_SECONDS = 600
MAX_WAIT_SECONDS = 65
BUSY_STATUSES = ("http_429", "http_503")  # the model's host had no room
BUSY_WAIT_SECONDS = 5
QUOTA_CACHE_SECONDS = 5
QUOTA_TIMEOUT_SECONDS = 5  # a slow answer must not hold up an upload
BUSY_MESSAGE = (
    "The free models are busy right now. Try again in a few minutes. The samples and the "
    "suggested questions still work."
)

log = logging.getLogger(__name__)


class LLMError(Exception):
    """The message is safe to show the user."""


class QuotaExhausted(LLMError):
    pass


@dataclass(frozen=True)
class ModelInfo:
    # The defaults apply when OpenRouter's model list cannot be read.
    images: bool = True
    tools: bool = True
    strict_schema: bool = False
    reasoning_mandatory: bool = False
    # Price per token of the paid version of the same model, if there is one.
    input_price: Decimal | None = None
    output_price: Decimal | None = None


@dataclass
class LLMResult:
    value: Any
    model: str
    call_ids: list[int] = field(default_factory=list)


@dataclass
class Reply:
    content: str
    tool_calls: list[tuple[str, str, str]]  # (id, name, arguments as JSON text)


@dataclass(frozen=True)
class TextDelta:
    """A piece of a streamed answer."""

    text: str


@dataclass(frozen=True)
class Turn:
    """The last item of a stream: the whole reply, and the log rows of every attempt."""

    reply: Reply
    call_ids: list[int]


def parse_catalog(listing: list[dict], models: list[str]) -> dict[str, ModelInfo]:
    by_id = {entry["id"]: entry for entry in listing}
    catalog = {}
    for name in models:
        entry = by_id.get(name)
        if entry is None:
            log.warning("model %s is not in OpenRouter's list", name)
            continue
        price = by_id.get(name.removesuffix(":free"), {}).get("pricing", {})
        catalog[name] = ModelInfo(
            images="image" in entry["architecture"]["input_modalities"],
            tools="tools" in entry["supported_parameters"],
            strict_schema="structured_outputs" in entry["supported_parameters"],
            reasoning_mandatory=bool((entry.get("reasoning") or {}).get("mandatory")),
            input_price=Decimal(price["prompt"]) if "prompt" in price else None,
            output_price=Decimal(price["completion"]) if "completion" in price else None,
        )
    return catalog


async def load_catalog(models: list[str]) -> dict[str, ModelInfo]:
    """Reads the public model list. This is not an LLM request and uses no quota."""
    try:
        async with httpx.AsyncClient(timeout=20) as http:
            response = await http.get(f"{BASE_URL}/models")
            response.raise_for_status()
            return parse_catalog(response.json()["data"], models)
    except (httpx.HTTPError, KeyError, ValueError):
        log.warning("could not read OpenRouter's model list, assuming basic capabilities")
        return {}


def create_api(api_key: str) -> AsyncOpenAI:
    # max_retries=0: the SDK's hidden retries would spend quota without being logged.
    return AsyncOpenAI(base_url=BASE_URL, api_key=api_key, max_retries=0, timeout=TIMEOUT_SECONDS)


class LLMClient:
    def __init__(
        self,
        models: list[str],
        catalog: dict[str, ModelInfo],
        api: AsyncOpenAI,
        record: Callable[[CallRecord], Awaitable[int]],
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        before_attempt: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        if not models:
            raise LLMError("No model is configured. Set LLM_DEFAULT_MODEL.")
        self.models = models
        self.catalog = catalog
        self._api = api
        self._record = record
        self._sleep = sleep
        self._before_attempt = before_attempt  # raises to stop a request being made
        self._resting_until: dict[str, float] = {}
        self._quota: tuple[float, dict | None] | None = None  # when asked, and the answer

    async def daily_quota(self) -> dict | None:
        """Today's free requests for the whole account: used, limit and remaining.

        Asking is not itself a request. The answer is kept for a few seconds, and is None when
        OpenRouter could not be asked.
        """
        if self._quota and time.monotonic() - self._quota[0] < QUOTA_CACHE_SECONDS:
            return self._quota[1]
        try:
            response = await self._api.get(
                "/key", cast_to=httpx.Response, options={"timeout": QUOTA_TIMEOUT_SECONDS}
            )
            quota = response.json()["data"]["free_model_daily_requests"]
        except (APIError, httpx.HTTPError, KeyError, ValueError):
            quota = None
        self._quota = (time.monotonic(), quota)
        return quota

    def _info(self, model: str) -> ModelInfo:
        return self.catalog.get(model, ModelInfo())

    def _candidates(
        self, models: list[str], *, has_images: bool = False, has_tools: bool = False
    ) -> list[str]:
        able = [
            m
            for m in models
            if (not has_images or self._info(m).images) and (not has_tools or self._info(m).tools)
        ]
        rested = [m for m in able if self._resting_until.get(m, 0) <= time.monotonic()]
        # If every model failed recently, trying them again beats refusing outright.
        return rested or able

    async def complete(
        self,
        *,
        purpose: str,
        prompt_version: str,
        messages: list[dict],
        parse: Callable[[Reply], Any],
        schema: dict | None = None,
        tools: list[dict] | None = None,
        has_images: bool = False,
        max_attempts: int = 3,
        models: list[str] | None = None,
        visitor_id: UUID | None = None,
        retry_when_busy: bool = True,
    ) -> LLMResult:
        """Returns the first reply that `parse` accepts, moving to the next model on failure.

        `parse` raises ValueError to reject a reply. `messages[0]` must be the system message.
        Measuring runs turn `retry_when_busy` off, so they make only the requests they announce.
        """
        candidates = self._candidates(
            models or self.models, has_images=has_images, has_tools=bool(tools)
        )
        if not candidates:
            raise LLMError("No configured model can read this kind of request.")

        call_ids: list[int] = []
        waited = False
        index = 0
        attempts = 0
        busy = 0  # attempts that failed only because a host was busy
        retried = not retry_when_busy
        while attempts < max_attempts:
            if not retried and _should_retry(busy, attempts, index, len(candidates), max_attempts):
                retried = True
                candidates.insert(index, candidates[0])  # the preferred model, once more
                await self._sleep(BUSY_WAIT_SECONDS)
            if index >= len(candidates):
                break
            model = candidates[index]
            attempts += 1
            if self._before_attempt:
                await self._before_attempt()
            record = CallRecord(
                purpose=purpose,
                model=model,
                prompt_version=prompt_version,
                status="ok",
                latency_ms=0,
                visitor_id=visitor_id,
            )
            started = time.monotonic()
            wait: float | None = None
            try:
                response = await self._api.chat.completions.create(
                    **self._request(model, messages, schema, tools)
                )
                self._add_usage(record, model, response)
                value = parse(_read_reply(response))
                self._resting_until.pop(model, None)
            except (APIError, httpx.HTTPError, ValueError) as error:
                wait = _note_failure(record, error, may_wait=not waited)

            record.latency_ms = int((time.monotonic() - started) * 1000)
            call_ids.append(await self._record(record))

            if record.status == "ok":
                return LLMResult(value=value, model=model, call_ids=call_ids)
            self._give_up_if_hopeless(record)
            if wait is not None:
                waited = True
                await self._sleep(wait)
                continue  # same model: it was our own per-minute limit, not the model
            busy += record.status in BUSY_STATUSES
            self._rest(model)
            index += 1

        raise _no_answer(busy, attempts)

    async def stream(
        self,
        *,
        purpose: str,
        prompt_version: str,
        messages: list[dict],
        tools: list[dict],
        tool_choice: str = "auto",
        max_attempts: int = 3,
        visitor_id: UUID | None = None,
    ) -> AsyncIterator[TextDelta | Turn]:
        """Like complete(), but yields the answer's text as it arrives, then one Turn.

        The next model is tried only while nothing has been yielded: switching halfway
        through an answer would garble it.
        """
        candidates = self._candidates(self.models, has_tools=True)
        if not candidates:
            raise LLMError("No configured model can use tools.")

        call_ids: list[int] = []
        waited = False
        index = 0
        attempts = 0
        busy = 0  # attempts that failed only because a host was busy
        retried = False
        while attempts < max_attempts:
            if not retried and _should_retry(busy, attempts, index, len(candidates), max_attempts):
                retried = True
                candidates.insert(index, candidates[0])  # the preferred model, once more
                await self._sleep(BUSY_WAIT_SECONDS)
            if index >= len(candidates):
                break
            model = candidates[index]
            attempts += 1
            if self._before_attempt:
                await self._before_attempt()
            record = CallRecord(
                purpose=purpose,
                model=model,
                prompt_version=prompt_version,
                status="cancelled",  # stays if the listener goes away before the end
                latency_ms=0,
                visitor_id=visitor_id,
            )
            started = time.monotonic()
            wait: float | None = None
            partial = _Partial()
            try:
                request = self._request(model, messages, None, tools)
                response = await self._api.chat.completions.create(
                    **request,
                    tool_choice=tool_choice,
                    stream=True,
                    stream_options={"include_usage": True},
                )
                async with response:
                    async for chunk in response:
                        if chunk.usage:
                            self._add_usage(record, model, chunk)
                        text = partial.add(chunk)
                        if text:
                            yield TextDelta(text)
                reply = partial.finish()
                record.status = "ok"
                self._resting_until.pop(model, None)
            except (APIError, httpx.HTTPError, ValueError) as error:
                wait = _note_failure(record, error, may_wait=not waited)
            finally:
                record.latency_ms = int((time.monotonic() - started) * 1000)
                # The request was spent even if the browser left, so log it regardless.
                with anyio.CancelScope(shield=True):
                    call_ids.append(await self._record(record))

            if record.status == "ok":
                yield Turn(reply, call_ids)
                return
            self._give_up_if_hopeless(record)
            if partial.started:
                self._rest(model)
                raise LLMError("The answer was interrupted. Please ask again.")
            if wait is not None:
                waited = True
                await self._sleep(wait)
                continue
            busy += record.status in BUSY_STATUSES
            self._rest(model)
            index += 1

        raise _no_answer(busy, attempts)

    def _rest(self, model: str) -> None:
        self._resting_until[model] = time.monotonic() + REST_SECONDS

    def _give_up_if_hopeless(self, record: CallRecord) -> None:
        """Raises for failures that another model would hit too."""
        if record.status == "daily_limit":
            raise QuotaExhausted("Today's free quota is used up. It resets at 05:30 IST.")
        if record.status in ("http_401", "http_402", "http_403"):
            raise LLMError("OpenRouter refused the request. Check the API key.")

    def _request(
        self, model: str, messages: list[dict], schema: dict | None, tools: list[dict] | None
    ) -> dict[str, Any]:
        info = self._info(model)
        request: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": MAX_OUTPUT_TOKENS * (2 if info.reasoning_mandatory else 1),
            "extra_body": {"reasoning": {"effort": "low" if info.reasoning_mandatory else "none"}},
        }
        if schema and info.strict_schema:
            request["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "reply", "strict": True, "schema": schema},
            }
        elif schema:
            # The model cannot enforce a schema, so it is described in the prompt instead.
            system = messages[0]["content"] + "\nReply with JSON matching this schema:\n"
            system += json.dumps(schema, separators=(",", ":"))
            request["messages"] = [{"role": "system", "content": system}, *messages[1:]]
            request["response_format"] = {"type": "json_object"}
        if tools:
            request["tools"] = tools
        return request

    def _add_usage(self, record: CallRecord, model: str, response: Any) -> None:
        usage = response.usage
        if usage is None:
            return
        record.input_tokens = usage.prompt_tokens
        record.output_tokens = usage.completion_tokens
        details = usage.prompt_tokens_details
        record.cached_tokens = details.cached_tokens if details else None
        cost = (usage.model_extra or {}).get("cost")
        record.cost_usd = Decimal(str(cost)) if cost is not None else None
        info = self._info(model)
        if info.input_price is not None and info.output_price is not None:
            record.list_price_usd = (
                usage.prompt_tokens * info.input_price + usage.completion_tokens * info.output_price
            )


def _should_retry(busy: int, attempts: int, index: int, models: int, max_attempts: int) -> bool:
    """Is it time to wait a moment and ask again?

    Only when every attempt so far found a busy host: after the last model, or before the last
    attempt if at least two have been tried.
    """
    if not attempts or busy < attempts:
        return False
    return index >= models or (attempts == max_attempts - 1 and attempts >= 2)


def _no_answer(busy: int, attempts: int) -> LLMError:
    if busy == attempts:
        return LLMError(BUSY_MESSAGE)
    return LLMError("No model could answer. Please try again in a few minutes.")


def _note_failure(record: CallRecord, error: Exception, *, may_wait: bool) -> float | None:
    """Fills in the log row. Returns how long to wait if the same model should be retried."""
    if isinstance(error, APIStatusError):
        record.status = f"http_{error.status_code}"
        record.error = f"{error.message}"[:120]
        detail = f"{error.body}".lower()
        if "free-models-per-day" in detail:
            record.status = "daily_limit"
        elif "free-models-per-min" in detail and may_wait:
            return _seconds_until_reset(error)
    elif isinstance(error, APITimeoutError | httpx.TimeoutException):
        record.status = "timeout"
    elif isinstance(error, APIConnectionError | httpx.HTTPError):
        record.status = "no_connection"
    elif isinstance(error, APIError):  # an error sent in the middle of a stream
        record.status = "stream_error"
    elif isinstance(error, ValidationError):
        record.status = "invalid_reply"
        # Field names and error types only: the values are invoice text.
        record.error = "; ".join(
            f"{'.'.join(map(str, e['loc']))}:{e['type']}" for e in error.errors()
        )[:200]
    else:
        record.status = "invalid_reply"
        record.error = type(error).__name__ + ": " + f"{error}"[:80]
    return None


class _Partial:
    """Puts a streamed reply back together from its chunks."""

    def __init__(self) -> None:
        self.content = ""
        self.started = False  # True once any text has been passed on
        self.calls: dict[int, list[str]] = {}  # position: [id, name, arguments]
        self.finish_reason: str | None = None

    def add(self, chunk: Any) -> str:
        """Returns the text to pass on now, if any."""
        if not chunk.choices:
            return ""
        choice = chunk.choices[0]
        self.finish_reason = choice.finish_reason or self.finish_reason
        for part in choice.delta.tool_calls or []:
            call = self.calls.setdefault(part.index, [f"call_{part.index}", "", ""])
            call[0] = part.id or call[0]
            if part.function:
                call[1] = part.function.name or call[1]
                call[2] += part.function.arguments or ""
        text = choice.delta.content or ""
        self.content += text
        if self.started:
            return text
        # Hold back leading blank lines, which some models send before calling a tool.
        if not self.content.strip():
            return ""
        self.started = True
        return self.content.lstrip()

    def finish(self) -> Reply:
        if self.finish_reason in (None, "length", "error"):
            raise ValueError(f"reply ended with {self.finish_reason}")
        calls = [tuple(self.calls[position]) for position in sorted(self.calls)]
        if not self.started and not calls:
            raise ValueError("empty reply")
        return Reply(content=self.content, tool_calls=calls)


def _read_reply(response: Any) -> Reply:
    # OpenRouter can return HTTP 200 with an error in place of an answer.
    if not response.choices:
        raise ValueError("no answer in the response")
    choice = response.choices[0]
    if choice.finish_reason in ("length", "error"):
        raise ValueError(f"reply ended with {choice.finish_reason}")
    message = choice.message
    calls = [
        (call.id, call.function.name, call.function.arguments) for call in message.tool_calls or []
    ]
    if not message.content and not calls:
        raise ValueError("empty reply")
    return Reply(content=message.content or "", tool_calls=calls)


def _seconds_until_reset(error: APIStatusError) -> float:
    """OpenRouter sends the reset time in milliseconds since 1970."""
    reset = error.response.headers.get("x-ratelimit-reset")
    if reset is None and isinstance(error.body, dict):
        headers = (error.body.get("metadata") or {}).get("headers") or {}
        reset = headers.get("X-RateLimit-Reset")
    try:
        seconds = float(reset) / 1000 - time.time()
    except (TypeError, ValueError):
        seconds = 60
    return min(max(seconds, 1), MAX_WAIT_SECONDS)


def parse_json(content: str) -> str:
    """Removes the ```json fence some models put around their reply."""
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0]
    return text
