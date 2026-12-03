from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, NonNegativeInt, TypeAdapter, ValidationError
from supabase import Client, ClientOptions, PostgrestAPIError, SupabaseException, create_client
from supabase_auth import User

from auth import bearer, get_current_user
from config import settings
from ingestion import IngestionRequest, IngestionResult, ingest_order, save_order
from pdf_reader import PdfTextError, extract_pdf_text

router = APIRouter()


class OrderSummary(BaseModel):
    id: UUID
    created_by: UUID
    order_number: str | None
    customer_name: str | None
    order_date: date | None
    status: Literal["pending", "processing", "needs_review", "completed", "failed"]
    created_at: datetime


class OldestReview(BaseModel):
    order_number: str | None
    wait_seconds: NonNegativeInt


class DashboardKpis(BaseModel):
    total_orders: NonNegativeInt
    orders_today: NonNegativeInt
    needs_review: NonNegativeInt
    awaiting_review_over_24_hours: NonNegativeInt
    submitting_employees_30d: NonNegativeInt
    email_orders: NonNegativeInt
    pdf_orders: NonNegativeInt
    unknown_source_orders: NonNegativeInt
    oldest_awaiting_review: OldestReview | None
    possible_duplicate_groups: NonNegativeInt
    extraction_attempts: NonNegativeInt
    successful_extractions: NonNegativeInt


@contextmanager
def _order_client(access_token: str, unavailable_message: str) -> Iterator[Client]:
    unavailable = HTTPException(status_code=503, detail=unavailable_message)

    try:
        with httpx.Client(timeout=10.0) as http_client:
            supabase = create_client(
                settings.supabase_url,
                settings.supabase_publishable_key,
                options=ClientOptions(
                    headers={"Authorization": f"Bearer {access_token}"},
                    persist_session=False,
                    auto_refresh_token=False,
                    postgrest_client_retry=False,
                    httpx_client=http_client,
                ),
            )
            yield supabase
    except PostgrestAPIError as error:
        if error.code in ("401", "PGRST301", "PGRST302", "PGRST303"):
            raise HTTPException(
                status_code=401,
                detail="Invalid or missing authentication credentials",
                headers={"WWW-Authenticate": "Bearer"},
            ) from None
        raise unavailable from None
    except (httpx.HTTPError, ValidationError, SupabaseException):
        raise unavailable from None


@router.get("/orders")
def list_orders(
    _user: Annotated[User, Depends(get_current_user)],
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> list[OrderSummary]:
    with _order_client(credentials.credentials, "Orders are temporarily unavailable") as supabase:
        response = (
            supabase.table("orders")
            .select("id,created_by,order_number,customer_name,order_date,status,created_at")
            .order("created_at", desc=True)
            .order("id")
            .execute()
        )
        return TypeAdapter(list[OrderSummary]).validate_python(response.data)


@router.get("/orders/kpis")
def dashboard_kpis(
    _user: Annotated[User, Depends(get_current_user)],
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> DashboardKpis:
    message = "Dashboard metrics are temporarily unavailable"
    with _order_client(credentials.credentials, message) as supabase:
        response = supabase.rpc("get_order_dashboard_kpis").execute()
        return DashboardKpis.model_validate(response.data)


@router.post("/orders", status_code=201)
def create_order(
    body: IngestionRequest,
    _user: Annotated[User, Depends(get_current_user)],
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> IngestionResult:
    return ingest_order(body.source_text, credentials.credentials)


@router.post("/orders/demo", status_code=201)
def create_demo_order(
    _user: Annotated[User, Depends(get_current_user)],
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> IngestionResult:
    order_data = {
        "order_number": f"DEMO-{uuid4().hex[:12].upper()}",
        "customer_name": "Demo Office Supplies",
        "customer_address": "10 Example Street, 10115 Berlin",
        "order_date": datetime.now(ZoneInfo("Europe/Berlin")).date().isoformat(),
        "source_text": "Sample purchase order for 2 demo keyboards.",
        "source_type": "demo",
        "status": "completed",
    }
    items = [
        {"product_code": "DEMO-KB-01", "description": "Demo keyboard", "quantity": 2, "unit": "pieces"}
    ]

    with _order_client(credentials.credentials, "Demo order storage is temporarily unavailable") as supabase:
        order_id = save_order(supabase, order_data, items)

    return IngestionResult(id=order_id, status="completed", review_reasons=[])


@router.post("/orders/pdf", status_code=201)
def create_order_from_pdf(
    file: Annotated[UploadFile, File()],
    _user: Annotated[User, Depends(get_current_user)],
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> IngestionResult:
    max_size = 5 * 1024 * 1024
    try:
        # The synchronous route runs in a worker thread; use the underlying file.
        try:
            pdf_bytes = file.file.read(max_size + 1)
        except (OSError, ValueError):
            raise HTTPException(status_code=422, detail="The uploaded PDF could not be read.") from None

        if len(pdf_bytes) > max_size:
            raise HTTPException(status_code=413, detail="The PDF file must not exceed 5 MiB.")

        try:
            source_text = extract_pdf_text(pdf_bytes)
        except PdfTextError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None

        return ingest_order(source_text, credentials.credentials, source_type="pdf")
    finally:
        file.file.close()
