from fastapi import FastAPI

app: FastAPI = FastAPI(title="Automated Orders API")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
