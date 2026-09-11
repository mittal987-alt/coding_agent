"""Extract searchable context from uploaded PDF and image files."""

from __future__ import annotations

from pathlib import Path


PDF_EXTENSIONS = {".pdf"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".gif"}
MAX_EXTRACTED_CHARS = 40_000


def extract_document_text(path: Path) -> str | None:
    """Return extracted text, or a useful status when extraction is unavailable."""
    suffix = path.suffix.lower()

    if suffix in PDF_EXTENSIONS:
        return _extract_pdf_text(path)

    if suffix in IMAGE_EXTENSIONS:
        return _extract_image_text(path)

    return None


def _extract_pdf_text(path: Path) -> str:
    try:
        import fitz
    except ImportError:
        return "PDF text extraction is unavailable because PyMuPDF is not installed."

    try:
        document = fitz.open(path)
        pages = [page.get_text("text") for page in document]
        text = "\n\n".join(page.strip() for page in pages if page.strip())
        if text:
            return text[:MAX_EXTRACTED_CHARS]
        return "This PDF contains no extractable text. It may require OCR."
    except Exception as exc:
        return f"PDF extraction failed: {exc}"


def _extract_image_text(path: Path) -> str:
    try:
        from PIL import Image
        import pytesseract
    except ImportError:
        return "Image OCR is unavailable because Pillow or pytesseract is not installed."

    try:
        text = pytesseract.image_to_string(Image.open(path)).strip()
        if text:
            return text[:MAX_EXTRACTED_CHARS]
        return "No readable text was detected in this image."
    except Exception as exc:
        return f"Image OCR failed: {exc}"
