import asyncio
import datetime as dt
from contextlib import asynccontextmanager
from functools import partial
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from psycopg_pool import AsyncConnectionPool

from app import calls, invoices, usage
from app.access import HEADER, VISITOR_HEADER, IdentifyCaller
from app.chat import ChatRequest, run_chat
from app.cleanup import delete_expired, delete_expired_hourly
from app.config import Settings, get_settings
from app.db import create_pool, record_call
from app.ingest import MAX_BYTES, BadFile
from app.limits import LimitBodySize, check_daily_limit, check_shared_quota
from app.llm import LLMClient, LLMError, QuotaExhausted, create_api, load_catalog
from app.stream import HEADERS, ui_message_stream

# The users are in India, and a server elsewhere would be a day behind for part of each day.
TIMEZONE = ZoneInfo("Asia/Kolkata")


def create_app(settings: Settings | None = None, llm: LLMClient | None = None) -> FastAPI:
    """Tests pass their own settings and a fake LLM client."""
    config = settings or get_settings()
    access_code = config.access_code.get_secret_value()
    ip_secret = config.ip_hash_secret.get_secret_value() or f"ip-hash:{config.database_url}"
    daily_limits = {
        "upload": (config.visitor_daily_uploads, config.ip_daily_uploads),
        "question": (config.visitor_daily_questions, config.ip_daily_questions),
    }

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with (
            create_pool(config.database_url) as pool,
            create_pool(config.database_readonly_url) as readonly_pool,
        ):
            app.state.pool = pool
            app.state.readonly_pool = readonly_pool
            app.state.llm = llm or LLMClient(
                config.llm_models,
                await load_catalog(config.llm_models),
                create_api(config.openrouter_api_key.get_secret_value()),
                partial(record_call, pool),
                before_attempt=partial(check_daily_limit, pool, config.daily_request_limit),
            )
            # The free host sleeps, so waking up is when expired uploads are most overdue.
            await delete_expired(pool)
            cleaner = asyncio.create_task(delete_expired_hourly(pool))
            try:
                yield
            finally:
                cleaner.cancel()

    app = FastAPI(title="InvoiceIQ", lifespan=lifespan)
    # The last one added runs first. CORS has to wrap the access check, or the browser
    # could not read the 401 and would report a network error.
    app.add_middleware(LimitBodySize)
    app.add_middleware(IdentifyCaller, code=access_code)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[config.frontend_origin],
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", HEADER, VISITOR_HEADER],
    )

    @app.exception_handler(BadFile)
    async def bad_file(_: Request, error: BadFile) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=400)

    @app.exception_handler(invoices.DemoReadOnly)
    async def demo_read_only(_: Request, error: invoices.DemoReadOnly) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=403)

    @app.exception_handler(LLMError)
    async def llm_error(_: Request, error: LLMError) -> JSONResponse:
        status = 429 if isinstance(error, QuotaExhausted) else 502
        return JSONResponse({"detail": str(error)}, status_code=status)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    def get_pool(request: Request) -> AsyncConnectionPool:
        return request.app.state.pool

    def get_visitor(request: Request) -> UUID | None:
        return request.state.visitor_id

    Pool = Annotated[AsyncConnectionPool, Depends(get_pool)]
    Visitor = Annotated[UUID | None, Depends(get_visitor)]

    async def use_allowance(request: Request, visitor: UUID | None, kind: usage.Kind) -> None:
        """Call just before a model will be asked. Raises if there is nothing left.

        The owner has no personal limit and may use the reserve, only the app's own limit.
        """
        pool = request.app.state.pool
        # If the whole app is out, the visitor should not be charged for being refused.
        await check_daily_limit(pool, config.daily_request_limit)
        if request.state.owner:
            return
        await check_shared_quota(request.app.state.llm, config.quota_reserve)
        address = request.headers.get(config.client_ip_header) or (
            request.client.host if request.client else ""
        )
        visitor_limit, ip_limit = daily_limits[kind]
        await usage.take(
            pool,
            kind,
            visitor,
            usage.hash_ip(address, ip_secret),
            visitor_limit=visitor_limit,
            ip_limit=ip_limit,
        )

    @app.get("/calls")
    async def list_calls(
        request: Request,
        pool: Pool,
        visitor: Visitor,
        limit: Annotated[int, Query(ge=1, le=200)] = 100,
    ) -> calls.CallLog:
        quota = await request.app.state.llm.daily_quota()
        found = await calls.list_calls(pool, limit, visitor, everyone=request.state.owner)
        return calls.CallLog(calls=found, quota=quota)

    @app.post("/chat")
    async def chat(body: ChatRequest, request: Request, visitor: Visitor) -> StreamingResponse:
        await use_allowance(request, visitor, "question")
        events = run_chat(
            request.app.state.llm,
            request.app.state.readonly_pool,
            body.history(),
            dt.datetime.now(TIMEZONE).date(),
            visitor,
        )
        return StreamingResponse(
            ui_message_stream(events), media_type="text/event-stream", headers=HEADERS
        )

    @app.post("/invoices", status_code=201)
    async def upload_invoice(
        file: UploadFile, request: Request, response: Response, pool: Pool, visitor: Visitor
    ) -> invoices.InvoiceOut:
        if visitor is None:  # the owner, without one, would save a row nobody could see
            raise HTTPException(400, f"Send a UUID in {VISITOR_HEADER} to upload.")
        # One byte over the limit is enough to know it is too large.
        data = await file.read(MAX_BYTES + 1)
        invoice, created = await invoices.process_upload(
            pool,
            request.app.state.llm,
            data,
            visitor,
            before_model_call=partial(use_allowance, request, visitor, "upload"),
        )
        if not created:
            response.status_code = 200
        return invoice

    @app.get("/invoices")
    async def list_invoices(
        pool: Pool,
        visitor: Visitor,
        status: Literal["ok", "needs_review", "reviewed"] | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> list[invoices.InvoiceSummary]:
        return await invoices.list_invoices(pool, visitor, status, limit)

    @app.get("/invoices/{invoice_id}")
    async def get_invoice(invoice_id: UUID, pool: Pool, visitor: Visitor) -> invoices.InvoiceOut:
        invoice = await invoices.get_invoice(pool, invoice_id, visitor)
        if invoice is None:
            raise HTTPException(404, "Invoice not found.")
        return invoice

    @app.patch("/invoices/{invoice_id}")
    async def update_invoice(
        invoice_id: UUID, update: invoices.InvoiceUpdate, pool: Pool, visitor: Visitor
    ) -> invoices.InvoiceOut:
        invoice = await invoices.update_invoice(pool, invoice_id, update, visitor)
        if invoice is None:
            raise HTTPException(404, "Invoice not found.")
        return invoice

    @app.delete("/invoices/{invoice_id}", status_code=204)
    async def delete_invoice(invoice_id: UUID, pool: Pool, visitor: Visitor) -> None:
        if not await invoices.delete_invoice(pool, invoice_id, visitor):
            raise HTTPException(404, "Invoice not found.")

    return app


app = create_app()
