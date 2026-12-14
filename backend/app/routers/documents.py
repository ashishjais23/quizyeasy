import asyncio
import json
import queue
import re
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse

from app.config import settings
from app.db.database import db
from app.models.schemas import DocumentDetail, DocumentListItem
from app.services.pdf_processor import (
    PDFExtractionError,
    extract_pdf_content,
    validate_pdf_bytes,
)
from app.services.structure_analyzer import analyze_document_structure
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _sanitize_filename(filename: str) -> str:
    base = Path(filename or "document.pdf").name
    cleaned = re.sub(r"[^A-Za-z0-9._\-\s()]", "_", base).strip()
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned or "document.pdf"


def _to_document_detail(record: Dict[str, Any]) -> DocumentDetail:
    return DocumentDetail(
        id=record["id"],
        filename=record["filename"],
        file_size_bytes=record["file_size_bytes"],
        page_count=record["page_count"],
        extraction_method=record["extraction_method"],
        ocr_pages=record.get("ocr_pages", 0),
        status=record["status"],
        word_count=record.get("word_count", 0),
        chapters=record["chapters"],
        created_at=record["created_at"],
        quiz_count=record.get("quiz_count", 0),
    )


def _process_and_store_pdf(
    *,
    raw_bytes: bytes,
    original_filename: str,
    progress_cb=None,
) -> DocumentDetail:
    validate_pdf_bytes(raw_bytes, settings.max_file_size_bytes)

    doc_id = uuid.uuid4().hex
    safe_name = _sanitize_filename(original_filename)
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_path = upload_dir / f"{doc_id}.pdf"
    stored_path.write_bytes(raw_bytes)

    try:
        processed = extract_pdf_content(stored_path, progress_cb=progress_cb)
        chapters, chunks = analyze_document_structure(processed, progress_cb=progress_cb)

        if progress_cb:
            progress_cb("saving", "Saving structured document index...", 98)

        record = db.save_document(
            doc_id=doc_id,
            filename=safe_name,
            file_size_bytes=len(raw_bytes),
            page_count=processed.page_count,
            extraction_method=processed.extraction_method,
            ocr_pages=processed.ocr_pages,
            status="ready",
            word_count=processed.word_count,
            chapters=chapters,
            chunks=chunks,
            file_path=str(stored_path),
        )
        return _to_document_detail(record)
    except Exception:
        # Clean up stored file if extraction or indexing fails
        if stored_path.exists():
            try:
                stored_path.unlink()
            except OSError:
                pass
        raise


@router.post(
    "/upload",
    response_model=DocumentDetail,
    dependencies=[Depends(enforce_rate_limit)],
)
async def upload_pdf(file: UploadFile = File(...)) -> DocumentDetail:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are accepted.",
        )

    raw_bytes = await file.read()
    try:
        return await asyncio.to_thread(
            _process_and_store_pdf,
            raw_bytes=raw_bytes,
            original_filename=file.filename,
        )
    except PDFExtractionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post(
    "/upload-stream",
    dependencies=[Depends(enforce_rate_limit)],
)
async def upload_pdf_stream(file: UploadFile = File(...)) -> StreamingResponse:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are accepted.",
        )

    raw_bytes = await file.read()
    original_filename = file.filename
    event_queue: "queue.Queue[Dict[str, Any]]" = queue.Queue()

    def progress_cb(stage: str, message: str, percent: int) -> None:
        event_queue.put(
            {
                "type": "progress",
                "stage": stage,
                "message": message,
                "percent": percent,
            }
        )

    def worker() -> None:
        try:
            detail = _process_and_store_pdf(
                raw_bytes=raw_bytes,
                original_filename=original_filename,
                progress_cb=progress_cb,
            )
            event_queue.put(
                {
                    "type": "complete",
                    "percent": 100,
                    "document": detail.model_dump(),
                }
            )
        except PDFExtractionError as exc:
            event_queue.put({"type": "error", "message": str(exc)})
        except Exception as exc:
            event_queue.put(
                {
                    "type": "error",
                    "message": f"Unexpected error while processing PDF: {exc}",
                }
            )
        finally:
            event_queue.put({"type": "_done"})

    threading.Thread(target=worker, daemon=True).start()

    async def event_generator():
        yield f"data: {json.dumps({'type': 'progress', 'stage': 'validating', 'message': 'Upload received. Starting PDF analysis...', 'percent': 5})}\n\n"
        idle_ticks = 0
        while True:
            try:
                evt = event_queue.get_nowait()
                idle_ticks = 0
            except queue.Empty:
                idle_ticks += 1
                if idle_ticks >= 40:  # ~2 seconds
                    idle_ticks = 0
                    yield ": keep-alive\n\n"
                await asyncio.sleep(0.05)
                continue
            if evt.get("type") == "_done":
                break
            yield f"data: {json.dumps(evt)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("", response_model=List[DocumentListItem])
async def list_documents() -> List[DocumentListItem]:
    items = db.list_documents()
    return [DocumentListItem(**item) for item in items]


@router.get("/{doc_id}", response_model=DocumentDetail)
async def get_document(doc_id: str) -> DocumentDetail:
    record = db.get_document(doc_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    return _to_document_detail(record)


@router.delete("/{doc_id}")
async def delete_document(doc_id: str) -> Dict[str, str]:
    file_path = db.delete_document(doc_id)
    if file_path is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    path_obj = Path(file_path)
    if path_obj.exists():
        try:
            path_obj.unlink()
        except OSError:
            pass
    return {"status": "deleted", "id": doc_id}
