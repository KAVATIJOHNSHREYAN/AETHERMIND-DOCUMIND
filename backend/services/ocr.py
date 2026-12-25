from __future__ import annotations

import io
import logging
from typing import Any

from PIL import Image, ImageEnhance, ImageOps

logger = logging.getLogger(__name__)

_ocr_engine = None
_ocr_failed = False

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}


def _get_ocr_engine():
    global _ocr_engine, _ocr_failed
    if _ocr_engine is not None or _ocr_failed:
        return _ocr_engine
    try:
        from rapidocr_onnxruntime import RapidOCR

        logger.info("Initializing offline RapidOCR (ONNX Runtime) engine...")
        _ocr_engine = RapidOCR()
        return _ocr_engine
    except Exception as exc:
        logger.warning("RapidOCR unavailable: %s", exc)
        _ocr_failed = True
        return None


def _preprocess_image(img: Image.Image) -> Image.Image:
    """Enhance contrast and sharpness for higher OCR precision on scans and photos."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    img = ImageEnhance.Contrast(img).enhance(1.25)
    img = ImageEnhance.Sharpness(img).enhance(1.3)
    return img


def ocr_image_bytes(raw_bytes: bytes) -> dict[str, Any]:
    """Run offline neural OCR on an image and return text, avg confidence, and line count."""
    engine = _get_ocr_engine()
    if engine is None:
        return {"text": "", "confidence": 0.0, "lines": 0, "available": False}

    try:
        img = _preprocess_image(Image.open(io.BytesIO(raw_bytes)))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        result, _ = engine(buf.getvalue())
        if not result:
            return {"text": "", "confidence": 0.0, "lines": 0, "available": True}

        lines: list[str] = []
        scores: list[float] = []
        for item in result:
            # RapidOCR item format: [box, text, confidence]
            if len(item) >= 3 and item[1]:
                lines.append(str(item[1]).strip())
                try:
                    scores.append(float(item[2]))
                except Exception:
                    pass

        avg_conf = round(sum(scores) / len(scores), 3) if scores else 0.0
        return {
            "text": "\n".join(lines).strip(),
            "confidence": avg_conf,
            "lines": len(lines),
            "available": True,
        }
    except Exception as exc:
        logger.warning("OCR image processing error: %s", exc)
        return {"text": "", "confidence": 0.0, "lines": 0, "available": True}


def ocr_pdf_pages(pdf_bytes: bytes, page_numbers: list[int] | None = None, dpi: int = 200) -> dict[int, dict[str, Any]]:
    """
    Render specified 1-indexed PDF pages using PyMuPDF and run offline RapidOCR.
    Returns a map of {page_number: {text, confidence, lines}}.
    """
    engine = _get_ocr_engine()
    if engine is None:
        return {}

    try:
        import fitz  # PyMuPDF
    except Exception as exc:
        logger.warning("PyMuPDF unavailable: %s", exc)
        return {}

    results: dict[int, dict[str, Any]] = {}
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        total = len(doc)
        targets = page_numbers if page_numbers is not None else list(range(1, total + 1))
        scale = dpi / 72.0
        mat = fitz.Matrix(scale, scale)

        for p_num in targets:
            if p_num < 1 or p_num > total:
                continue
            page = doc[p_num - 1]
            pix = page.get_pixmap(matrix=mat, alpha=False)
            ocr_res = ocr_image_bytes(pix.tobytes("png"))
            results[p_num] = ocr_res
    finally:
        doc.close()

    return results
