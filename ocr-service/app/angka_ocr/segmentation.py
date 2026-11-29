from __future__ import annotations

from dataclasses import dataclass, field
import numpy as np
from PIL import Image
import scipy.ndimage as ndi


@dataclass
class BoundingBox:
    y_min: int
    y_max: int
    x_min: int
    x_max: int

    @property
    def height(self) -> int:
        return self.y_max - self.y_min

    @property
    def width(self) -> int:
        return self.x_max - self.x_min

    @property
    def y_center(self) -> float:
        return (self.y_min + self.y_max) / 2.0

    @property
    def x_center(self) -> float:
        return (self.x_min + self.x_max) / 2.0


@dataclass
class RowSlice:
    bbox: BoundingBox
    is_notation: bool
    voice_label: str | None = None
    crop: np.ndarray = field(default_factory=lambda: np.zeros((0, 0), dtype=bool))


@dataclass
class SystemSlice:
    system_index: int
    bbox: BoundingBox
    voice_rows: dict[str, RowSlice] = field(default_factory=dict)
    lyric_rows: dict[str, RowSlice] = field(default_factory=dict)


def binarize_image(img: Image.Image, threshold: int = 200) -> np.ndarray:
    """Converts a PIL Image to a binary numpy array where ink (dark pixels) = 1, background = 0."""
    gray = img.convert("L")
    arr = np.array(gray)
    # Ink is dark pixels (< threshold)
    binary_ink = (arr < threshold).astype(bool)
    return binary_ink


def find_header_band(binary_ink: np.ndarray) -> tuple[BoundingBox | None, int]:
    """Examines top 15% of the page to find any header text band (title, key, time signature).
    Returns (header_bbox, system_search_y_start)."""
    h, w = binary_ink.shape
    top_limit = int(h * 0.20)
    top_region = binary_ink[:top_limit, :]

    h_proj = np.sum(top_region, axis=1)
    ink_rows = np.where(h_proj > w * 0.01)[0]
    if len(ink_rows) == 0:
        return None, 0

    header_y_max = int(ink_rows[-1]) + 10
    header_bbox = BoundingBox(y_min=0, y_max=header_y_max, x_min=0, x_max=w)
    return header_bbox, header_y_max


def detect_systems_on_page(binary_ink: np.ndarray, y_start: int = 0) -> list[BoundingBox]:
    """Segments vertical SATB systems on a page based on horizontal projection analysis and whitespace gaps."""
    h, w = binary_ink.shape
    page_content = binary_ink[y_start:, :]
    content_h = page_content.shape[0]

    if content_h < 30:
        return []

    # Horizontal projection: count ink pixels per row
    h_proj = np.sum(page_content, axis=1)

    # Threshold for considering a row as having ink
    min_ink_threshold = max(3, int(w * 0.005))
    has_ink = h_proj > min_ink_threshold

    # Find continuous blocks of ink and white space
    labeled, num_features = ndi.label(has_ink)
    if num_features == 0:
        return []

    slices = ndi.find_objects(labeled)
    raw_blocks: list[tuple[int, int]] = []
    for s in slices:
        b_start = s[0].start
        b_stop = s[0].stop
        if b_stop - b_start >= 1:
            raw_blocks.append((b_start + y_start, b_stop + y_start))

    if not raw_blocks:
        return []

    # In SATB, a single system consists of 4 voice rows + 1-2 lyric rows,
    # with relatively small vertical gaps between rows, and larger gaps between systems.
    # Group raw row blocks into systems if the gap between them is small.
    system_boxes: list[BoundingBox] = []
    current_system_start = raw_blocks[0][0]
    current_system_end = raw_blocks[0][1]

    # Calculate average gap between consecutive blocks
    gaps: list[int] = []
    for i in range(len(raw_blocks) - 1):
        gap = raw_blocks[i + 1][0] - raw_blocks[i][1]
        gaps.append(gap)

    # A system gap is significantly larger than the inter-line gap
    system_gap_threshold = max(25, int(np.median(gaps) * 1.8)) if gaps else 30

    for i in range(len(raw_blocks) - 1):
        gap = raw_blocks[i + 1][0] - raw_blocks[i][1]
        if gap > system_gap_threshold:
            # End current system
            system_boxes.append(
                BoundingBox(
                    y_min=max(0, current_system_start - 5),
                    y_max=min(h, current_system_end + 5),
                    x_min=0,
                    x_max=w,
                )
            )
            current_system_start = raw_blocks[i + 1][0]
            current_system_end = raw_blocks[i + 1][1]
        else:
            current_system_end = raw_blocks[i + 1][1]

    system_boxes.append(
        BoundingBox(
            y_min=max(0, current_system_start - 5),
            y_max=min(h, current_system_end + 5),
            x_min=0,
            x_max=w,
        )
    )

    return system_boxes


def segment_rows_in_system(binary_ink: np.ndarray, system_bbox: BoundingBox) -> list[RowSlice]:
    """Extracts individual rows (notation lines and lyric lines) within a system."""
    sys_crop = binary_ink[system_bbox.y_min:system_bbox.y_max, system_bbox.x_min:system_bbox.x_max]
    h, w = sys_crop.shape

    h_proj = np.sum(sys_crop, axis=1)
    min_ink = max(3, int(w * 0.005))
    has_ink = h_proj > min_ink

    labeled, num_features = ndi.label(has_ink)
    if num_features == 0:
        return []

    slices = ndi.find_objects(labeled)
    rows: list[RowSlice] = []

    for s in slices:
        r_start = s[0].start
        r_stop = s[0].stop
        r_h = r_stop - r_start
        if r_h < 6:
            continue

        abs_y_min = system_bbox.y_min + r_start
        abs_y_max = system_bbox.y_min + r_stop

        # Crop row
        row_crop = binary_ink[abs_y_min:abs_y_max, system_bbox.x_min:system_bbox.x_max]

        # Determine if this row is notation or lyrics:
        # Notation rows have vertical bar lines (tall connected components) and digits.
        is_notation = check_if_notation_row(row_crop)

        rows.append(
            RowSlice(
                bbox=BoundingBox(y_min=abs_y_min, y_max=abs_y_max, x_min=system_bbox.x_min, x_max=system_bbox.x_max),
                is_notation=is_notation,
                crop=row_crop,
            )
        )

    return rows


def check_if_notation_row(row_crop: np.ndarray) -> bool:
    """Checks whether a row is a notation row or a lyric row based on presence of vertical bar lines,
    horizontal duration lines, and character aspect ratios."""
    rh, rw = row_crop.shape
    if rh < 8 or rw < 20:
        return False

    labeled, num_features = ndi.label(row_crop)
    if num_features == 0:
        return False

    slices = ndi.find_objects(labeled)
    has_tall_bar = False
    has_horizontal_beam = False
    digit_like_count = 0

    for s in slices:
        ch = s[0].stop - s[0].start
        cw = s[1].stop - s[1].start

        # Bar line: tall, thin stroke spanning most of row height
        if ch >= rh * 0.60 and (cw <= 6 or ch / max(1, cw) >= 3.0):
            has_tall_bar = True

        # Beam: wide horizontal stroke
        if cw >= 15 and cw / max(1, ch) >= 2.5:
            has_horizontal_beam = True

        # Digits: moderate height and aspect ratio
        if 0.35 * rh <= ch <= 0.95 * rh and 0.25 <= cw / max(1, ch) <= 1.2:
            digit_like_count += 1

    if has_tall_bar or has_horizontal_beam:
        return True

    return digit_like_count >= 3
