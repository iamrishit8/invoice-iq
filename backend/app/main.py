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

from app import calls, invoices
from app.access import HEADER, VISITOR_HEADER, IdentifyCaller
from app.chat import ChatRequest, run_chat
from app.config import Settings, get_settings
from app.db import create_pool, record_call
from app.ingest import MAX_BYTES, BadFile
from app.limits import LimitBodySize, check_daily_limit
from app.llm import LLMClient, LLMError, QuotaExhausted, create_api, load_catalog
from app.stream import HEADERS, ui_message_stream

# The users are in India, and a server elsewhere would be a day behind for part of each day.
TIMEZONE = ZoneInfo("Asia/Kolkata")


def create_app(settings: Settings | None = None, llm: LLMClient | None = None) -> FastAPI:
    """Tests pass their own settings and a fake LLM client."""
    config = settings or get_settings()
    access_code = config.access_code.get_secret_value()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not access_code:
            raise RuntimeError("Set ACCESS_CODE in backend/.env.")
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
            yield

    app = FastAPI(title="InvoiceIQ", lifespan=lifespan)
    # The last one added runs first. CORS has to wrap the access check, or the browser
    # could not read the 401 and would report a network error.
    app.add_middleware(LimitBodySize)
    app.add_middleware(IdentifyCaller, code=access_code)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[config.frontend_origin],
        allow_methods=["GET", "POST", "PATCH"],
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

    def get_visitor(request: Request) -> UUID:
        return request.state.visitor_id

    Pool = Annotated[AsyncConnectionPool, Depends(get_pool)]
    Visitor = Annotated[UUID, Depends(get_visitor)]

    @app.get("/calls")
    async def list_calls(
        request: Request,
        pool: Pool,
        visitor: Visitor,
        limit: Annotated[int, Query(ge=1, le=200)] = 100,
    ) -> calls.CallLog:
        quota = await request.app.state.llm.daily_quota()
        return calls.CallLog(calls=await calls.list_calls(pool, limit, visitor), quota=quota)

    @app.post("/chat")
    async def chat(body: ChatRequest, request: Request, visitor: Visitor) -> StreamingResponse:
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
        # One byte over the limit is enough to know it is too large.
        data = await file.read(MAX_BYTES + 1)
        invoice, created = await invoices.process_upload(pool, request.app.state.llm, data, visitor)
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

    return app


app = create_app()
