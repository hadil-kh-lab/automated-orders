from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta
import re
from typing import Annotated, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, NonNegativeInt, PositiveInt, TypeAdapter, ValidationError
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


class OrderItem(BaseModel):
    id: UUID
    line_number: PositiveInt
    product_code: str | None
    description: str | None
    quantity: FiniteFloat | None
    unit: str | None


class OrderDetails(OrderSummary):
    customer_address: str | None
    source_type: Literal["email", "pdf", "demo"] | None
    source_text: str | None
    items: list[OrderItem]


DemoText = Annotated[str, Field(strict=True, min_length=1, max_length=500)]


class DemoOrderItem(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    product_code: DemoText
    description: DemoText
    quantity: Annotated[FiniteFloat, Field(gt=0)]
    unit: DemoText


class DemoOrder(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    order_number: DemoText
    customer_name: DemoText
    customer_address: Annotated[str, Field(strict=True, min_length=1, max_length=2000)]
    order_date: date
    items: Annotated[list[DemoOrderItem], Field(min_length=1, max_length=50)]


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


class PeriodKpis(BaseModel):
    total_orders: NonNegativeInt
    completed_orders: NonNegativeInt
    needs_review: NonNegativeInt
    awaiting_review_over_24_hours: NonNegativeInt
    submitting_employees: NonNegativeInt
    email_orders: NonNegativeInt
    pdf_orders: NonNegativeInt
    unknown_source_orders: NonNegativeInt
    oldest_awaiting_review: OldestReview | None
    possible_duplicate_groups: NonNegativeInt
    extraction_attempts: NonNegativeInt
    successful_extractions: NonNegativeInt


class TrendDay(BaseModel):
    date: date
    count: NonNegativeInt


class DashboardReport(BaseModel):
    kpis: PeriodKpis
    order_trend: list[TrendDay]


class PeriodOrder(BaseModel):
    id: UUID
    created_by: UUID
    order_number: str | None
    customer_name: str | None
    status: Literal["pending", "processing", "needs_review", "completed", "failed"]
    source_type: Literal["email", "pdf", "demo"] | None
    created_at: datetime


class PeriodAttempt(BaseModel):
    succeeded: bool


def _period_rows(
    supabase: Client, table: str, columns: str, starts_at: datetime, ends_at: datetime, as_of: datetime,
) -> Iterator[dict]:
    offset = 0
    while True:
        response = (
            supabase.table(table).select(columns)
            .gte("created_at", starts_at.isoformat()).lt("created_at", ends_at.isoformat())
            .lte("created_at", as_of.isoformat()).order("created_at").order("id")
            .range(offset, offset + 499).execute()
        )
        rows = TypeAdapter(list[dict]).validate_python(response.data)
        if not rows:
            return
        yield from rows
        # Continue until an empty page, even if the project's row cap is below 500.
        offset += len(rows)


def _dashboard_report_from_tables(supabase: Client, start_date: date, end_date: date) -> DashboardReport:
    berlin = ZoneInfo("Europe/Berlin")
    as_of = datetime.now(UTC)
    starts_at = datetime.combine(start_date, time.min, berlin).astimezone(UTC)
    ends_at = datetime.combine(end_date + timedelta(days=1), time.min, berlin).astimezone(UTC)
    daily_counts = {start_date + timedelta(days=day): 0 for day in range((end_date - start_date).days + 1)}
    kpis = PeriodKpis(
        total_orders=0, completed_orders=0, needs_review=0, awaiting_review_over_24_hours=0,
        submitting_employees=0, email_orders=0, pdf_orders=0, unknown_source_orders=0,
        oldest_awaiting_review=None, possible_duplicate_groups=0,
        extraction_attempts=0, successful_extractions=0,
    )
    employees = set()
    references: Counter[tuple[str, str]] = Counter()
    oldest_created_at = None
    for row in _period_rows(
        supabase, "orders", "id,created_by,order_number,customer_name,status,source_type,created_at",
        starts_at, ends_at, as_of,
    ):
        order = PeriodOrder.model_validate(row)
        daily_counts[order.created_at.astimezone(berlin).date()] += 1
        kpis.total_orders += 1
        kpis.completed_orders += order.status == "completed"
        employees.add(order.created_by)
        if order.source_type == "email":
            kpis.email_orders += 1
        elif order.source_type == "pdf":
            kpis.pdf_orders += 1
        elif order.source_type is None:
            kpis.unknown_source_orders += 1
        if order.status == "needs_review":
            kpis.needs_review += 1
            wait_seconds = max(0, int((as_of - order.created_at).total_seconds()))
            kpis.awaiting_review_over_24_hours += order.created_at < as_of - timedelta(hours=24)
            if oldest_created_at is None or order.created_at < oldest_created_at:
                oldest_created_at = order.created_at
                kpis.oldest_awaiting_review = OldestReview(
                    order_number=order.order_number, wait_seconds=wait_seconds,
                )
        customer = re.sub(r"^\s+|\s+$", "", order.customer_name or "").lower()
        reference = re.sub(r"^\s+|\s+$", "", order.order_number or "").lower()
        if customer and reference:
            references[(customer, reference)] += 1
    kpis.submitting_employees = len(employees)
    kpis.possible_duplicate_groups = sum(count > 1 for count in references.values())
    for row in _period_rows(
        supabase, "order_extraction_attempts", "succeeded", starts_at, ends_at, as_of,
    ):
        attempt = PeriodAttempt.model_validate(row)
        kpis.extraction_attempts += 1
        kpis.successful_extractions += attempt.succeeded
    return DashboardReport(
        kpis=kpis, order_trend=[TrendDay(date=day, count=count) for day, count in daily_counts.items()],
    )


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


@router.get("/orders/dashboard")
def dashboard_report(
    start_date: date,
    end_date: date,
    _user: Annotated[User, Depends(get_current_user)],
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> DashboardReport:
    today = datetime.now(ZoneInfo("Europe/Berlin")).date()
    if start_date > end_date or end_date > today or (end_date - start_date).days >= 3660:
        raise HTTPException(
            status_code=422,
            detail="Choose a date range of up to 10 years ending on or before today.",
        )
    with _order_client(credentials.credentials, "Dashboard metrics are temporarily unavailable") as supabase:
        try:
            response = supabase.rpc("get_order_dashboard_report", {
                "p_start_date": start_date.isoformat(),
                "p_end_date": end_date.isoformat(),
            }).execute()
        except PostgrestAPIError as error:
            if error.code != "PGRST202":
                raise
            # Existing databases can serve periods before the optional aggregation migration.
            return _dashboard_report_from_tables(supabase, start_date, end_date)
        return DashboardReport.model_validate(response.data)


@router.get("/orders/{order_id}")
def get_order(
    order_id: UUID,
    _user: Annotated[User, Depends(get_current_user)],
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> OrderDetails:
    with _order_client(credentials.credentials, "Order details are temporarily unavailable") as supabase:
        response = (
            supabase.table("orders")
            .select(
                "id,created_by,order_number,customer_name,customer_address,order_date,"
                "status,created_at,source_type,source_text,"
                "items:order_items(id,line_number,product_code,description,quantity,unit)"
            )
            .eq("id", str(order_id))
            .limit(1)
            .execute()
        )
        matches = TypeAdapter(list[OrderDetails]).validate_python(response.data)
        if not matches:
            raise HTTPException(status_code=404, detail="Order not found")
        order = matches[0]
        order.items.sort(key=lambda item: item.line_number)
        return order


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
    body: DemoOrder | None = None,
) -> IngestionResult:
    if body is None:
        body = DemoOrder(
            order_number=f"DEMO-{uuid4().hex[:12].upper()}",
            customer_name="Demo Office Supplies",
            customer_address="10 Example Street, 10115 Berlin",
            order_date=datetime.now(ZoneInfo("Europe/Berlin")).date(),
            items=[DemoOrderItem(
                product_code="DEMO-KB-01", description="Demo keyboard", quantity=2, unit="pieces"
            )],
        )

    source_lines = [
        f"Purchase order: {body.order_number}",
        f"Customer: {body.customer_name}",
        f"Address: {body.customer_address}",
        f"Order date: {body.order_date.isoformat()}",
        "Items:",
        *(f"{item.product_code} | {item.description} | {item.quantity:g} {item.unit}" for item in body.items),
    ]
    order_data = {
        "order_number": body.order_number,
        "customer_name": body.customer_name,
        "customer_address": body.customer_address,
        "order_date": body.order_date.isoformat(),
        "source_text": "\n".join(source_lines),
        "source_type": "demo",
        "status": "completed",
    }
    items = [item.model_dump() for item in body.items]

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
