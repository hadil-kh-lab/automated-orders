from typing import Annotated

from fastapi import Depends, FastAPI
from supabase_auth import User

from auth import get_current_user
from orders import router as orders_router

app: FastAPI = FastAPI(title="Automated Orders API")
app.include_router(orders_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/me")
def me(user: Annotated[User, Depends(get_current_user)]) -> dict[str, str | None]:
    return {"id": user.id, "email": user.email}
