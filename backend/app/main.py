from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="BelegPilot API")


class HealthResponse(BaseModel):
    status: str


@app.get("/api/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")