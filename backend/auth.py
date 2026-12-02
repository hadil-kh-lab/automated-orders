from typing import Annotated

import httpx
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError
from supabase import (
    AuthApiError,
    AuthError,
    AuthRetryableError,
    AuthUnknownError,
    ClientOptions,
    SupabaseException,
    create_client,
)
from supabase_auth import User

from config import settings

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    unauthorized = HTTPException(
        status_code=401,
        detail="Invalid or missing authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    unavailable = HTTPException(
        status_code=503,
        detail="Authentication service temporarily unavailable",
    )

    if credentials is None or not credentials.credentials.strip():
        raise unauthorized

    try:
        with httpx.Client(timeout=10.0) as http_client:
            supabase = create_client(
                settings.supabase_url,
                settings.supabase_publishable_key,
                options=ClientOptions(
                    persist_session=False,
                    auto_refresh_token=False,
                    httpx_client=http_client,
                ),
            )
            response = supabase.auth.get_user(jwt=credentials.credentials)
    except (
        AuthRetryableError,
        AuthUnknownError,
        httpx.HTTPError,
        ValidationError,
        SupabaseException,
    ):
        raise unavailable from None
    except AuthApiError as error:
        if error.status in (408, 429) or error.status >= 500:
            raise unavailable from None
        raise unauthorized from None
    except AuthError:
        raise unauthorized from None

    if response is None or response.user is None:
        raise unauthorized

    return response.user
