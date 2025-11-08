from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile

from app.models import TenderExtractionResponse
from app.services.tender_parser import extract_tender_details


app = FastAPI(
    title="Tender Technical Specification Extractor",
    version="0.1.0",
    description=(
        "Upload a GeM tender PDF and retrieve structured metadata together with the "
        "technical specifications for each product by crawling the linked specification PDFs."
    ),
)


async def _write_upload_to_disk(upload: UploadFile) -> Path:
    suffix = Path(upload.filename or "tender.pdf").suffix or ".pdf"
    data = await upload.read()
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    try:
        temp_file.write(data)
        temp_file.flush()
    finally:
        temp_file.close()
    return Path(temp_file.name)


@app.post("/parse-tender", response_model=TenderExtractionResponse)
async def parse_tender(file: UploadFile = File(...)) -> TenderExtractionResponse:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a PDF file.")

    pdf_path = await _write_upload_to_disk(file)
    try:
        return extract_tender_details(pdf_path)
    except Exception as exc:  # pragma: no cover - defensive catch
        raise HTTPException(status_code=500, detail=f"Failed to parse tender: {exc}") from exc
    finally:
        try:
            pdf_path.unlink(missing_ok=True)
        except Exception:
            pass

