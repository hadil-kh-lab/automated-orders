from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, TypeAdapter, ValidationError
from supabase import ClientOptions, PostgrestAPIError, SupabaseException, create_client
from supabase_auth import User

from auth import bearer, get_current_user
from config import settings
from ingestion import IngestionRequest, IngestionResult, ingest_order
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


@router.get("/orders")
def list_orders(
    _user: Annotated[User, Depends(get_current_user)],
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> list[OrderSummary]:
    unavailable = HTTPException(status_code=503, detail="Orders are temporarily unavailable")

    try:
        with httpx.Client(timeout=10.0) as http_client:
            supabase = create_client(
                settings.supabase_url,
                settings.supabase_publishable_key,
                options=ClientOptions(
                    headers={"Authorization": f"Bearer {credentials.credentials}"},
                    persist_session=False,
                    auto_refresh_token=False,
                    postgrest_client_retry=False,
                    httpx_client=http_client,
                ),
            )
            response = (
                supabase.table("orders")
                .select(
                    "id,created_by,order_number,customer_name,order_date,status,created_at"
                )
                .order("created_at", desc=True)
                .order("id")
                .execute()
            )
            orders = TypeAdapter(list[OrderSummary]).validate_python(response.data)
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

    return orders


@router.post("/orders", status_code=201)
def create_order(
    body: IngestionRequest,
    _user: Annotated[User, Depends(get_current_user)],
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> IngestionResult:
    return ingest_order(body.source_text, credentials.credentials)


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

        return ingest_order(source_text, credentials.credentials)
    finally:
        file.file.close()
