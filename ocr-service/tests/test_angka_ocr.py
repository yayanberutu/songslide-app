import io
import json
from PIL import Image, ImageDraw
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.angka_ocr.header import parse_header_text
from app.angka_ocr.lyrics import (
    check_lyric_alignment,
    count_notation_slots_from_string,
    split_lyric_syllables,
)
from app.angka_ocr.recognition import (
    BoundingBox,
    NotationComponent,
    parse_notation_line_components,
)
from app.angka_ocr.segmentation import (
    binarize_image,
    check_if_notation_row,
    detect_systems_on_page,
)


@pytest.fixture
def client():
    return TestClient(app)


def test_header_parser_variants():
    # Various real-world Indonesian hymnal / SATB header styles
    k, t = parse_header_text("The Lord Bless You and Keep You\nC = do; 4 ketuk, Andante")
    assert k == "C"
    assert t == "4/4"

    k2, t2 = parse_header_text("G = do; 3/4")
    assert k2 == "G"
    assert t2 == "3/4"

    k3, t3 = parse_header_text("Bes = do; 4/4")
    assert k3 == "Bes"
    assert t3 == "4/4"

    k4, t4 = parse_header_text("do = F; 2 ketuk")
    assert k4 == "F"
    assert t4 == "2/4"

    # Default to C when header has no key signature
    k5, t5 = parse_header_text("Hymn without key indication")
    assert k5 == "C"
    assert t5 == "4/4"


def test_lyric_slot_counter_rules():
    # Matching notation-parser.ts rules
    assert count_notation_slots_from_string("| 1 2 3 4 | 5 6 7 1' |") == 8
    assert count_notation_slots_from_string("| 1 (2 3) 4 5 |") == 4  # Slur is 1 slot
    assert count_notation_slots_from_string("| 1 . 0 | 2 . 0 |") == 2  # Rest and dot are 0 slots
    assert count_notation_slots_from_string("| [1 2] [3 4] |") == 4  # Beams count children
    assert count_notation_slots_from_string("| 1, . 1, 1, | 5, . 5, 1, |") == 6


def test_lyric_syllable_splitting_and_alignment():
    syllables = split_lyric_syllables("The Lord bless you and keep you")
    assert len(syllables) == 7

    syllables_hyphen = split_lyric_syllables("Hal - le - lu - jah")
    assert len(syllables_hyphen) == 4

    # Perfect alignment (7 syllables and 7 slots) -> no warning
    notation_7_slots = "| 1 2 3 4 | 5 6 7 |"
    warn = check_lyric_alignment(notation_7_slots, "The Lord bless you and keep you", "Sopran", 1)
    assert warn is None

    # Mismatch: 7 syllables for 6 slots -> warning reported!
    notation_6_slots = "| 1 2 3 4 | 5 6 |"
    warn_mismatch = check_lyric_alignment(notation_6_slots, "The Lord bless you and keep you", "Sopran", 1)
    assert warn_mismatch is not None
    assert "Mismatch lirik suara Sopran pada sistem 1" in warn_mismatch
    assert "7 suku kata untuk 6 slot notasi" in warn_mismatch


def test_dot_disambiguation_logic():
    # Draw a synthetic line with digit 1, octave high dot, digit 5, octave low dot, and extension dot
    # We test parse_notation_line_components with a synthetic bitmap
    img = Image.new("1", (300, 50), color=1)  # white background
    draw = ImageDraw.Draw(img)

    # Vertical bar at x=10
    draw.line([(10, 5), (10, 45)], fill=0, width=2)

    # Note 1 at x=30 (height 15 to 35)
    draw.line([(30, 15), (30, 35)], fill=0, width=2)
    # High octave dot above note 1 at x=30, y=8
    draw.rectangle([(29, 7), (31, 9)], fill=0)

    # Extension dot at baseline x=50, y=32
    draw.rectangle([(49, 31), (51, 33)], fill=0)

    # Note 5 (simulated with line) at x=70
    draw.line([(70, 15), (70, 35)], fill=0, width=2)
    # Low octave dot below note 5 at x=70, y=42
    draw.rectangle([(69, 41), (71, 43)], fill=0)

    # End bar at x=100
    draw.line([(100, 5), (100, 45)], fill=0, width=2)

    arr = binarize_image(img)
    row_bbox = BoundingBox(y_min=0, y_max=50, x_min=0, x_max=300)
    notation_str, warnings = parse_notation_line_components(arr, row_bbox)

    # Verify high octave dot produced "'", low octave produced ",", and baseline dot produced "."
    assert "'" in notation_str
    assert "," in notation_str
    assert "." in notation_str
    assert "|" in notation_str


def test_duration_beam_line():
    img = Image.new("1", (200, 50), color=1)
    draw = ImageDraw.Draw(img)

    # Two notes under a beam
    draw.line([(30, 20), (30, 35)], fill=0, width=2)
    draw.line([(50, 20), (50, 35)], fill=0, width=2)
    # Beam horizontal line over notes
    draw.line([(25, 10), (55, 10)], fill=0, width=3)

    arr = binarize_image(img)
    row_bbox = BoundingBox(y_min=0, y_max=50, x_min=0, x_max=200)
    notation_str, _ = parse_notation_line_components(arr, row_bbox)

    # Check beam group brackets [...]
    assert "[" in notation_str and "]" in notation_str


def test_system_segmentation_multi_system():
    # Create an image with 2 systems (each system having 4 notation lines)
    img = Image.new("1", (400, 600), color=1)
    draw = ImageDraw.Draw(img)

    # System 1: y from 50 to 200
    for y in [60, 90, 120, 150]:
        draw.line([(20, y), (350, y)], fill=0, width=2)  # staff line
        draw.line([(20, y - 5), (20, y + 15)], fill=0, width=2)  # bar

    # System 2: y from 350 to 500 (gap of 150 pixels)
    for y in [360, 390, 420, 450]:
        draw.line([(20, y), (350, y)], fill=0, width=2)
        draw.line([(20, y - 5), (20, y + 15)], fill=0, width=2)

    arr = binarize_image(img)
    systems = detect_systems_on_page(arr, y_start=0)
    assert len(systems) == 2
    assert systems[0].y_min < 220
    assert systems[1].y_min > 300


def test_error_when_no_systems_detected(client):
    # Empty white image
    img = Image.new("RGB", (200, 200), color=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    response = client.post(
        "/omr/angka-satb",
        files={"file": ("empty.png", buf.getvalue(), "image/png")},
    )
    assert response.status_code == 422
    data = response.json()
    assert "detail" in data
    assert "Tidak ada sistem partitur notasi angka SATB yang berhasil dikenali" in data["detail"]


def test_full_pipeline_with_mock_override(client, monkeypatch):
    # Test endpoint with mock JSON environment variable to verify response structure
    mock_payload = {
        "status": "COMPLETED",
        "notationType": "angka",
        "detectedKeySignature": "C",
        "detectedTimeSignature": "4/4",
        "systemCount": 1,
        "voicesDetected": ["sopran", "alto", "tenor", "bass"],
        "partiturLines": [
            {
                "lineOrder": 1,
                "voices": {
                    "sopran": {
                        "notation": "| 1 . 3 5 | [5 4] 3 2 . |",
                        "lyric": "The Lord bless you and keep you",
                    },
                    "alto": {
                        "notation": "| 1 . 1 3 | [3 2] 1 7, . |",
                        "lyric": "",
                    },
                    "tenor": {
                        "notation": "| 3 . 5 1' | [1' 7] 5 5 . |",
                        "lyric": "",
                    },
                    "bass": {
                        "notation": "| 1, . 1, 1, | 5, . 5, 1, . |",
                        "lyric": "The Lord bless you and keep you",
                    },
                },
            }
        ],
        "lines": ["| 1 . 3 5 | [5 4] 3 2 . |"],
        "rawNotation": "| 1 . 3 5 | [5 4] 3 2 . |",
        "warnings": [],
    }

    monkeypatch.setenv("MOCK_ANGKA_SATB_JSON", json.dumps(mock_payload))

    img = Image.new("RGB", (100, 100), color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    response = client.post(
        "/omr/angka-satb",
        files={"file": ("lutkin_sample.png", buf.getvalue(), "image/png")},
    )

    assert response.status_code == 200
    res = response.json()
    assert res["status"] == "COMPLETED"
    assert res["notationType"] == "angka"
    assert res["detectedKeySignature"] == "C"
    assert res["systemCount"] == 1
    assert "sopran" in res["voicesDetected"]
    assert len(res["partiturLines"]) == 1
    assert res["partiturLines"][0]["voices"]["sopran"]["notation"] == "| 1 . 3 5 | [5 4] 3 2 . |"
    assert res["partiturLines"][0]["voices"]["sopran"]["lyric"] == "The Lord bless you and keep you"


def test_unsupported_symbols_ignored_and_ambiguous_noise_warning():
    # Test that dynamics ('p', 'f') and noise do not fabricate notation tokens, and trigger appropriate warnings
    img = Image.new("1", (250, 60), color=1)
    draw = ImageDraw.Draw(img)

    # A bar and note
    draw.line([(10, 5), (10, 55)], fill=0, width=2)
    draw.line([(30, 20), (30, 45)], fill=0, width=2)

    # Dynamics marking (wide, low height)
    draw.line([(60, 25), (120, 25)], fill=0, width=1)

    # Ambiguous speck (blob that doesn't fit standard patterns)
    draw.rectangle([(150, 20), (155, 30)], fill=0)

    # End bar
    draw.line([(200, 5), (200, 55)], fill=0, width=2)

    arr = binarize_image(img)
    row_bbox = BoundingBox(y_min=0, y_max=60, x_min=0, x_max=250)
    notation_str, warnings = parse_notation_line_components(arr, row_bbox)

    # Notation should only have the bar and note, no dynamic letters like 'p' or 'f'
    assert "|" in notation_str
    assert "p" not in notation_str and "f" not in notation_str
    # Ambiguous marking should be logged in warnings
    assert len(warnings) > 0
    assert any("diabaikan" in w or "berkeyakinan rendah" in w for w in warnings)


def test_multipage_pdf_processing(client):
    # Create 2 pages of synthetic scores and save as multi-page PDF
    def make_score_page():
        page = Image.new("RGB", (400, 400), color="white")
        d = ImageDraw.Draw(page)
        # 1 system with 4 lines
        for y in [60, 100, 140, 180]:
            d.line([(20, y), (350, y)], fill="black", width=2)
            d.line([(20, y - 5), (20, y + 15)], fill="black", width=2)
            d.line([(350, y - 5), (350, y + 15)], fill="black", width=2)
        return page

    page1 = make_score_page()
    page2 = make_score_page()

    buf = io.BytesIO()
    page1.save(buf, format="PDF", save_all=True, append_images=[page2])
    pdf_bytes = buf.getvalue()

    response = client.post(
        "/omr/angka-satb",
        files={"file": ("multipage_partitur.pdf", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 200
    res = response.json()
    assert res["status"] == "COMPLETED"
    assert res["notationType"] == "angka"
    # Should detect 2 systems (1 per page)
    assert res["systemCount"] == 2
    assert len(res["partiturLines"]) == 2
    assert res["partiturLines"][0]["lineOrder"] == 1
    assert res["partiturLines"][1]["lineOrder"] == 2

