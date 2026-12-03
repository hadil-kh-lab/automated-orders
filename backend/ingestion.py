import logging
from typing import Literal
from uuid import UUID

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, field_validator
from supabase import Client, ClientOptions, PostgrestAPIError, SupabaseException, create_client

from config import settings
from extraction import ExtractionError, extract_order


logger = logging.getLogger(__name__)


class IngestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_text: str = Field(strict=True, min_length=1, max_length=20_000)

    @field_validator("source_text")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Source text must not be blank.")
        return value


class IngestionResult(BaseModel):
    id: UUID
    status: Literal["completed", "needs_review"]
    review_reasons: list[str]


def _nullable_text(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip() or None


def _record_extraction_attempt(supabase: Client, succeeded: bool) -> None:
    try:
        supabase.table("order_extraction_attempts").insert(
            {"succeeded": succeeded}, returning="minimal"
        ).execute()
    except (PostgrestAPIError, httpx.HTTPError, SupabaseException):
        # Metrics are supplementary. Preserve the outcome of the order request.
        logger.warning("Unable to record the order extraction attempt.")


def save_order(
    supabase: Client, order_data: dict[str, str | None], items: list[dict[str, str | float | None]]
) -> UUID:
    response = supabase.rpc(
        "create_order_with_items", {"p_order": order_data, "p_items": items}
    ).execute()
    return TypeAdapter(UUID).validate_python(response.data)


def ingest_order(
    source_text: str, access_token: str, *, source_type: Literal["email", "pdf"] = "email"
) -> IngestionResult:
    try:
        IngestionRequest(source_text=source_text)
    except ValidationError:
        raise HTTPException(
            status_code=422,
            detail="Source text must contain 1 to 20,000 characters and must not be blank.",
        ) from None

    unavailable = HTTPException(status_code=503, detail="Order storage is temporarily unavailable")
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
            try:
                extracted = extract_order(source_text)
            except ExtractionError:
                _record_extraction_attempt(supabase, succeeded=False)
                raise HTTPException(
                    status_code=503, detail="Order extraction is temporarily unavailable"
                ) from None

            _record_extraction_attempt(supabase, succeeded=True)

            if extracted.classification == "not_order":
                raise HTTPException(status_code=422, detail="The submitted text is not a purchase order.")

            # Prototype assumptions: customer name/address/date and at least one item
            # with a product code, quantity and unit are required for completeness.
            # Order number and item description are optional. "completed" means these
            # extraction checks passed; it does not mean transfer to an ERP succeeded.
            review_reasons: list[str] = []
            if extracted.classification == "uncertain":
                review_reasons.append("Order classification is uncertain.")
            for field in ("customer_name", "customer_address", "order_date"):
                value = getattr(extracted, field)
                if value is None or (isinstance(value, str) and not value.strip()):
                    review_reasons.append(f"Missing {field}.")
            if not extracted.items:
                review_reasons.append("Missing items.")
            for index, item in enumerate(extracted.items):
                for field in ("product_code", "quantity", "unit"):
                    value = getattr(item, field)
                    if value is None or (isinstance(value, str) and not value.strip()):
                        review_reasons.append(f"Missing items[{index}].{field}.")

            status: Literal["completed", "needs_review"] = "needs_review" if review_reasons else "completed"
            order_data = {
                "order_number": _nullable_text(extracted.order_number),
                "customer_name": _nullable_text(extracted.customer_name),
                "customer_address": _nullable_text(extracted.customer_address),
                "order_date": extracted.order_date.isoformat() if extracted.order_date else None,
                "source_text": source_text,
                "source_type": source_type,
                "status": status,
            }
            items = [
                {
                    "product_code": _nullable_text(item.product_code),
                    "description": _nullable_text(item.description),
                    "quantity": item.quantity,
                    "unit": _nullable_text(item.unit),
                }
                for item in extracted.items
            ]

            order_id = save_order(supabase, order_data, items)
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

    return IngestionResult(id=order_id, status=status, review_reasons=review_reasons)
