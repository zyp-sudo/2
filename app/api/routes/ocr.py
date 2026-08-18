"""Local RapidOCR endpoint for mixed Chinese/English resume images."""

from __future__ import annotations

import logging

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.services.rapid_ocr import recognize_image_bytes

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ocr", tags=["ocr"])


@router.post("/image")
async def ocr_image(file: UploadFile = File(...)) -> dict:
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="empty image")
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="image too large")
    try:
        return recognize_image_bytes(data, file.filename or "resume.png")
    except Exception as exc:
        logger.exception("RapidOCR failed for %s", file.filename)
        raise HTTPException(status_code=500, detail=f"OCR failed: {exc}") from exc
