from __future__ import annotations

import io
from PIL import Image
import pypdfium2 as pdfium


def is_pdf(filename: str, content_type: str | None = None) -> bool:
    if filename.lower().endswith(".pdf"):
        return True
    if content_type and "pdf" in content_type.lower():
        return True
    return False


def render_pdf_pages_to_images(pdf_bytes: bytes, scale: float = 3.0) -> list[Image.Image]:
    """Renders all pages of a PDF document into a list of PIL Images."""
    try:
        doc = pdfium.PdfDocument(pdf_bytes)
    except Exception as exc:
        raise ValueError(f"Gagal membaca file PDF: {exc}") from exc

    if len(doc) == 0:
        raise ValueError("File PDF kosong (0 halaman).")

    images: list[Image.Image] = []
    for page in doc:
        bitmap = page.render(scale=scale)
        images.append(bitmap.to_pil().convert("RGB"))

    return images


def load_input_images(file_bytes: bytes, filename: str, content_type: str | None = None) -> list[Image.Image]:
    """Loads input file bytes as a list of PIL Images (1 for image files, >=1 for PDFs)."""
    if is_pdf(filename, content_type):
        return render_pdf_pages_to_images(file_bytes)

    try:
        img = Image.open(io.BytesIO(file_bytes)).convert("RGB")
        return [img]
    except Exception as exc:
        raise ValueError(f"File gambar tidak valid atau rusak: {exc}") from exc
