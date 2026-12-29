"""The only file that talks to OpenRouter. Every attempt is logged to llm_calls."""

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import httpx
from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI
from pydantic import ValidationError

from app.db import CallRecord

BASE_URL = "https://openrouter.ai/api/v1"
TIMEOUT_SECONDS = 90
MAX_OUTPUT_TOKENS = 4000
REST_SECONDS = 600
MAX_WAIT_SECONDS = 65

log = logging.getLogger(__name__)


class LLMError(Exception):
    """The message is safe to show the user."""


class QuotaExhausted(LLMError):
    pass


@dataclass(frozen=True)
class ModelInfo:
    # The defaults apply when OpenRouter's model list cannot be read.
    images: bool = True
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
    ) -> None:
        if not models:
            raise LLMError("No model is configured. Set LLM_DEFAULT_MODEL.")
        self.models = models
        self.catalog = catalog
        self._api = api
        self._record = record
        self._sleep = sleep
        self._resting_until: dict[str, float] = {}

    def _info(self, model: str) -> ModelInfo:
        return self.catalog.get(model, ModelInfo())

    def _candidates(self, models: list[str], has_images: bool) -> list[str]:
        able = [m for m in models if not has_images or self._info(m).images]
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
    ) -> LLMResult:
        """Returns the first reply that `parse` accepts, moving to the next model on failure.

        `parse` raises ValueError to reject a reply. `messages[0]` must be the system message.
        """
        candidates = self._candidates(models or self.models, has_images)
        if not candidates:
            raise LLMError("No configured model can read images.")

        call_ids: list[int] = []
        waited = False
        index = 0
        attempts = 0
        while attempts < max_attempts and index < len(candidates):
            model = candidates[index]
            attempts += 1
            record = CallRecord(
                purpose=purpose,
                model=model,
                prompt_version=prompt_version,
                status="ok",
                latency_ms=0,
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
            except APIStatusError as error:
                detail = f"{error.body}".lower()
                record.status = f"http_{error.status_code}"
                record.error = f"{error.message}"[:120]
                if "free-models-per-day" in detail:
                    record.status = "daily_limit"
                elif "free-models-per-min" in detail and not waited:
                    wait = _seconds_until_reset(error)
            except (APITimeoutError, APIConnectionError) as error:
                record.status = "timeout" if isinstance(error, APITimeoutError) else "no_connection"
            except ValidationError as error:
                record.status = "invalid_reply"
                # Field names and error types only: the values are invoice text.
                record.error = "; ".join(
                    f"{'.'.join(map(str, e['loc']))}:{e['type']}" for e in error.errors()
                )[:200]
            except ValueError as error:
                record.status = "invalid_reply"
                record.error = type(error).__name__ + ": " + f"{error}"[:80]

            record.latency_ms = int((time.monotonic() - started) * 1000)
            call_ids.append(await self._record(record))

            if record.status == "ok":
                return LLMResult(value=value, model=model, call_ids=call_ids)
            if record.status == "daily_limit":
                raise QuotaExhausted("Today's free quota is used up. It resets at 05:30 IST.")
            if record.status in ("http_401", "http_402", "http_403"):
                raise LLMError("OpenRouter refused the request. Check the API key.")
            if wait is not None:
                waited = True
                await self._sleep(wait)
                continue  # same model: it was our own per-minute limit, not the model
            self._resting_until[model] = time.monotonic() + REST_SECONDS
            index += 1

        raise LLMError("No model could answer. Please try again in a few minutes.")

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
