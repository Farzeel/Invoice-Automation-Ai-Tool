import logging
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile
from openai import OpenAIError
from pydantic import BaseModel

from app.extraction import extract_invoice
from app.schemas import InvoiceData
from app.uploads import MAX_FILE_SIZE, detect_file_type
from app.validation import find_issues

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
logger = logging.getLogger(__name__)

app = FastAPI(title="BelegPilot API")


class HealthResponse(BaseModel):
    status: str

@app.get("/api/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")

class UploadResponse(BaseModel):
    filename: str
    invoice: InvoiceData
    issues: list[str]


@app.post("/api/invoices/upload")
def upload_invoice(file: UploadFile) -> UploadResponse:
    content = file.file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(413, "File is larger than 10 MB")

    content_type = detect_file_type(content)
    if content_type is None:
        raise HTTPException(415, "Only PDF, PNG or JPEG files are allowed")

    try:
        invoice = extract_invoice(content, content_type)
    except (OpenAIError, ValueError):
        logger.exception("Extraction failed")
        raise HTTPException(502, "Could not extract data from this invoice")

    return UploadResponse(
        filename=file.filename or "unknown",
        invoice=invoice,
        issues=find_issues(invoice),
    )