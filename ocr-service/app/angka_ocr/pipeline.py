from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from fastapi import HTTPException
from PIL import Image

from app.angka_ocr.header import parse_header_text
from app.angka_ocr.lyrics import check_lyric_alignment
from app.angka_ocr.models import AngkaSatbOmrResponse, PartiturLineDraft, VoiceData
from app.angka_ocr.pdf_utils import load_input_images
from app.angka_ocr.recognition import parse_notation_line_components
from app.angka_ocr.segmentation import (
    binarize_image,
    detect_systems_on_page,
    find_header_band,
    segment_rows_in_system,
)


def process_angka_satb(
    file_bytes: bytes,
    filename: str,
    content_type: str | None = None,
) -> dict[str, Any]:
    """Processes an uploaded SATB notasi angka partitur (image or multi-page PDF),
    running the CV + OCR pipeline to convert it into SongSlide's multi-voice draft format."""

    # 1. Check for test / mock environment variable overrides
    mock_file = os.getenv("MOCK_ANGKA_SATB_FILE")
    if mock_file and os.path.exists(mock_file):
        with open(mock_file, "r", encoding="utf-8") as f:
            return json.loads(f.read())

    mock_json = os.getenv("MOCK_ANGKA_SATB_JSON")
    if mock_json:
        return json.loads(mock_json)

    # 2. Load input images (multi-page PDF produces multiple images)
    try:
        page_images = load_input_images(file_bytes, filename, content_type)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Gagal memproses file partitur: {exc}",
        )

    if not page_images:
        raise HTTPException(
            status_code=422,
            detail="File partitur tidak memiliki halaman yang dapat dibaca.",
        )

    all_warnings: list[str] = []
    detected_key = "C"
    detected_time = "4/4"
    partitur_lines: list[PartiturLineDraft] = []
    system_counter = 1

    # 3. Process header from first page
    first_page = page_images[0]
    first_binary = binarize_image(first_page)
    header_bbox, header_y_end = find_header_band(first_binary)

    # Simple text heuristic or OCR for header text
    header_text = extract_header_text_from_crop(first_page, header_bbox)
    if header_text:
        detected_key, detected_time = parse_header_text(header_text)

    # 4. Process each page sequentially
    for page_idx, page_img in enumerate(page_images):
        binary_ink = binarize_image(page_img)
        # On first page, skip header area; on subsequent pages, start from top
        y_start = header_y_end if page_idx == 0 else 0

        # Segment systems on page
        sys_boxes = detect_systems_on_page(binary_ink, y_start=y_start)
        for sys_box in sys_boxes:
            rows = segment_rows_in_system(binary_ink, sys_box)
            if not rows:
                continue

            # Classify rows into 4 voice lines (S, A, T, B) and lyric rows
            notation_rows = [r for r in rows if r.is_notation]
            lyric_rows = [r for r in rows if not r.is_notation]

            if len(notation_rows) == 0:
                continue

            # Standard SATB voices
            voice_keys = ["sopran", "alto", "tenor", "bass"]
            voices_dict: dict[str, VoiceData] = {}

            # Map notation rows to voice keys
            for v_idx, n_row in enumerate(notation_rows[:4]):
                voice_id = voice_keys[v_idx] if v_idx < len(voice_keys) else f"voice_{v_idx + 1}"
                notation_str, line_warns = parse_notation_line_components(n_row.crop, n_row.bbox)
                for w in line_warns:
                    all_warnings.append(f"Sistem {system_counter} ({voice_id}): {w}")

                # Locate corresponding lyric row if any sits immediately under this notation row
                matched_lyric = ""
                for l_row in lyric_rows:
                    if 0 <= l_row.bbox.y_min - n_row.bbox.y_max <= 35:
                        matched_lyric = extract_lyric_text_from_row(page_img, l_row.bbox)
                        break

                # Align lyrics to notation slots and verify
                if matched_lyric and notation_str:
                    align_warn = check_lyric_alignment(
                        notation=notation_str,
                        lyric=matched_lyric,
                        voice_label=voice_id.capitalize(),
                        system_idx=system_counter,
                    )
                    if align_warn:
                        all_warnings.append(align_warn)

                voices_dict[voice_id] = VoiceData(
                    notation=notation_str,
                    lyric=matched_lyric,
                )

            # Ensure all 4 SATB voices are present in the draft
            for vk in voice_keys:
                if vk not in voices_dict:
                    voices_dict[vk] = VoiceData(notation="", lyric="")

            partitur_lines.append(
                PartiturLineDraft(
                    lineOrder=system_counter,
                    voices=voices_dict,
                )
            )
            system_counter += 1

    # 5. Verify that at least one system was detected
    if not partitur_lines:
        raise HTTPException(
            status_code=422,
            detail="Tidak ada sistem partitur notasi angka SATB yang berhasil dikenali dari file yang diunggah.",
        )

    # 6. Build response
    sopran_lines = [pl.voices.get("sopran", VoiceData()).notation for pl in partitur_lines]
    raw_notation = "\n".join(sopran_lines)

    response = AngkaSatbOmrResponse(
        status="COMPLETED",
        notationType="angka",
        detectedKeySignature=detected_key,
        detectedTimeSignature=detected_time,
        systemCount=len(partitur_lines),
        voicesDetected=["sopran", "alto", "tenor", "bass"],
        partiturLines=partitur_lines,
        lines=sopran_lines,
        rawNotation=raw_notation,
        warnings=all_warnings,
    )

    return response.model_dump()


def extract_header_text_from_crop(page_img: Image.Image, bbox: Any) -> str:
    """Attempts OCR or text detection on the header crop."""
    if not bbox:
        return ""

    try:
        import pytesseract  # type: ignore

        crop = page_img.crop((bbox.x_min, bbox.y_min, bbox.x_max, bbox.y_max))
        return pytesseract.image_to_string(crop)
    except Exception:
        # Fallback if tesseract is not installed: return empty so it defaults to C
        return ""


def extract_lyric_text_from_row(page_img: Image.Image, bbox: Any) -> str:
    """Extracts lyric text from a lyric line bounding box."""
    try:
        import pytesseract  # type: ignore

        crop = page_img.crop((bbox.x_min, bbox.y_min, bbox.x_max, bbox.y_max))
        text = pytesseract.image_to_string(crop)
        return " ".join(text.split())
    except Exception:
        return ""
