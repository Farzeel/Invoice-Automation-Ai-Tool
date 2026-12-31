from fastapi import FastAPI, HTTPException, UploadFile
from pydantic import BaseModel

from app.uploads import MAX_FILE_SIZE, detect_file_type

app = FastAPI(title="BelegPilot API")


class HealthResponse(BaseModel):
    status: str


class UploadResponse(BaseModel):
    filename: str
    content_type: str
    size_bytes: int


@app.get("/api/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.post("/api/invoices/upload")
async def upload_invoice(file: UploadFile) -> UploadResponse:
    content = await file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(413, "File is larger than 10 MB")

    content_type = detect_file_type(content)
    if content_type is None:
        raise HTTPException(415, "Only PDF, PNG or JPEG files are allowed")

    return UploadResponse(
        filename=file.filename or "unknown",
        content_type=content_type,
        size_bytes=len(content),
    )