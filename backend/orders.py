from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, TypeAdapter, ValidationError
from supabase import ClientOptions, PostgrestAPIError, SupabaseException, create_client
from supabase_auth import User

from auth import bearer, get_current_user
from config import settings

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
