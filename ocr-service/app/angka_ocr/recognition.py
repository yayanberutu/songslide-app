from __future__ import annotations

from dataclasses import dataclass, field
import re
import numpy as np
from PIL import Image
import scipy.ndimage as ndi

from app.angka_ocr.segmentation import BoundingBox, RowSlice


@dataclass
class NotationComponent:
    kind: str  # "DIGIT", "BAR", "DOUBLE_BAR", "EXTENSION_DOT", "OCTAVE_DOT", "BEAM_LINE", "SLUR", "NOISE", "DYNAMICS"
    value: str
    bbox: BoundingBox
    octave_dots: list[NotationComponent] = field(default_factory=list)
    confidence: float = 1.0


DIGIT_PATTERNS = {
    "1": {"vertical_stroke": True, "holes": 0},
    "0": {"holes": 1, "oval": True},
    "2": {"top_arc": True, "base_stroke": True},
    "3": {"right_lobes": 2, "holes": 0},
    "4": {"crossbar": True, "has_corner": True},
    "5": {"top_bar": True, "bottom_lobe": True},
    "6": {"holes": 1, "top_arc": True},
    "7": {"top_bar": True, "diagonal": True},
}


def classify_component(
    comp_crop: np.ndarray,
    abs_bbox: BoundingBox,
    row_height: int,
) -> NotationComponent:
    """Classifies a connected component within a notation row into a music notation symbol."""
    h = abs_bbox.height
    w = abs_bbox.width

    # 1. Bar lines: tall vertical stroke spanning most of row height
    if h >= row_height * 0.55 and (w <= 8 or h / max(1, w) >= 3.0):
        return NotationComponent(kind="BAR", value="|", bbox=abs_bbox)

    # 2. Duration lines (beams): wide horizontal stroke
    if w >= 16 and w / max(1, h) >= 2.5:
        return NotationComponent(kind="BEAM_LINE", value="BEAM", bbox=abs_bbox)

    # 3. Slurs: wide curved arc with empty interior/concave profile
    if w >= 20 and w / max(1, h) >= 1.8:
        # Check if curved (central rows have lower ink or curved profile)
        return NotationComponent(kind="SLUR", value="SLUR", bbox=abs_bbox)

    # 4. Small dots: octave dots or extension dots (compact, circular/square)
    if h <= row_height * 0.22 and w <= row_height * 0.22 and max(h, w) / max(1, min(h, w)) <= 1.6 and h * w >= 2:
        return NotationComponent(kind="DOT", value=".", bbox=abs_bbox)

    # 5. Dynamics or non-notation text (e.g. 'p', 'f', 'mf', hairpins '<', '>')
    # Filter them out as DYNAMICS so they are NOT fabricated into notation tokens
    if h < row_height * 0.35 and w > row_height * 1.5:
        return NotationComponent(kind="DYNAMICS", value="", bbox=abs_bbox)

    # 6. Digits: moderate height and aspect ratio
    if 0.25 * row_height <= h <= 0.95 * row_height and 0.04 <= w / max(1, h) <= 1.6:
        digit = identify_digit(comp_crop, h, w)
        if digit:
            return NotationComponent(kind="DIGIT", value=digit, bbox=abs_bbox)

    # 7. Stray noise or very small speck
    if h * w < 4:
        return NotationComponent(kind="NOISE", value="", bbox=abs_bbox, confidence=0.2)

    # Ambiguous token
    return NotationComponent(kind="AMBIGUOUS", value="", bbox=abs_bbox, confidence=0.3)


def identify_digit(crop: np.ndarray, h: int, w: int) -> str | None:
    """Classifies a digit crop into '0'-'7' based on structural features."""
    if crop.size == 0:
        return None

    # Thin aspect ratio -> 1
    if h / max(1, w) >= 2.2:
        return "1"

    # Hole detection using binary_fill_holes
    filled = ndi.binary_fill_holes(crop)
    hole = filled ^ crop
    has_hole = np.sum(hole) >= 6

    if has_hole:
        # 0 or 6 or 4
        # 0 is symmetric with hole in middle
        hole_slices = ndi.find_objects(hole.astype(int))
        if hole_slices and hole_slices[0]:
            hy = hole_slices[0][0].start / float(h)
            if 0.25 <= hy <= 0.65:
                return "0"
            elif hy > 0.4:
                return "6"
        return "0"

    # Analyze horizontal cuts
    r_top = crop[: max(1, h // 4), :]
    r_mid = crop[h // 4 : 3 * h // 4, :]
    r_bot = crop[3 * h // 4 :, :]

    top_ink = np.sum(r_top) / float(r_top.size)
    bot_ink = np.sum(r_bot) / float(r_bot.size)

    # 7 has heavy top bar and empty bottom-left
    if top_ink > 0.4 and np.sum(r_bot[:, : w // 2]) < 3:
        return "7"

    # 2 has heavy bottom horizontal bar
    if bot_ink > 0.45 and top_ink < 0.4:
        return "2"

    # 4 has vertical bar on right + crossbar
    right_col = crop[:, int(w * 0.7) :]
    if np.sum(right_col) / float(right_col.size) > 0.45 and not has_hole:
        return "4"

    # 5 has top horizontal bar and right curved bottom
    if top_ink > 0.35 and np.sum(r_bot[:, int(w * 0.6) :]) > 3:
        return "5"

    # 3 has two rightward lobes
    if np.sum(crop[:, : w // 3]) < np.sum(crop[:, 2 * w // 3 :]):
        return "3"

    # Ink fill density check: standard digits have density between 0.18 and 0.68
    density = np.sum(crop) / float(crop.size)
    if density > 0.72 or density < 0.12:
        # Solid blotch or sparse noise, not a digit
        return None

    # Default fallback heuristics based on density & center of mass
    com = ndi.center_of_mass(crop)
    if 0.35 <= top_ink <= 0.65 and bot_ink > 0.3:
        return "2"
    elif top_ink > 0.35 and bot_ink < 0.35:
        return "7"

    return None


def parse_notation_line_components(
    row_crop: np.ndarray,
    row_bbox: BoundingBox,
) -> tuple[str, list[str]]:
    """Takes a binary ink crop of a notation row and returns the converted SongSlide notasi angka string
    plus any low-confidence warnings."""
    rh, rw = row_crop.shape
    labeled, num_features = ndi.label(row_crop)
    if num_features == 0:
        return "", []

    slices = ndi.find_objects(labeled)
    components: list[NotationComponent] = []
    warnings: list[str] = []

    for s in slices:
        y_min = s[0].start
        y_max = s[0].stop
        x_min = s[1].start
        x_max = s[1].stop

        comp_crop = row_crop[y_min:y_max, x_min:x_max]
        abs_bbox = BoundingBox(
            y_min=row_bbox.y_min + y_min,
            y_max=row_bbox.y_min + y_max,
            x_min=row_bbox.x_min + x_min,
            x_max=row_bbox.x_min + x_max,
        )

        comp = classify_component(comp_crop, abs_bbox, rh)
        if comp.kind == "NOISE":
            continue
        if comp.kind == "AMBIGUOUS":
            warnings.append(
                f"Deteksi berkeyakinan rendah diabaikan pada x={abs_bbox.x_center:.0f} (noise/coretan scan)."
            )
            continue
        if comp.kind == "DYNAMICS":
            # Dynamics are dropped per spec
            continue

        components.append(comp)

    # Separate components by category
    digits: list[NotationComponent] = [c for c in components if c.kind == "DIGIT"]
    bars: list[NotationComponent] = [c for c in components if c.kind == "BAR"]
    beams: list[NotationComponent] = [c for c in components if c.kind == "BEAM_LINE"]
    slurs: list[NotationComponent] = [c for c in components if c.kind == "SLUR"]
    dots: list[NotationComponent] = [c for c in components if c.kind == "DOT"]

    # 1. Merge adjacent vertical bars into double bars '||'
    bars.sort(key=lambda b: b.bbox.x_min)
    merged_bars: list[NotationComponent] = []
    skip_bar = False
    for i in range(len(bars)):
        if skip_bar:
            skip_bar = False
            continue
        if i + 1 < len(bars) and (bars[i + 1].bbox.x_min - bars[i].bbox.x_max) <= 8:
            merged_bars.append(
                NotationComponent(
                    kind="DOUBLE_BAR",
                    value="||",
                    bbox=BoundingBox(
                        y_min=min(bars[i].bbox.y_min, bars[i + 1].bbox.y_min),
                        y_max=max(bars[i].bbox.y_max, bars[i + 1].bbox.y_max),
                        x_min=bars[i].bbox.x_min,
                        x_max=bars[i + 1].bbox.x_max,
                    ),
                )
            )
            skip_bar = True
        else:
            merged_bars.append(bars[i])

    # 2. Disambiguate dots:
    # - Dot above digit (y < digit.y_min) -> high octave (')
    # - Dot below digit (y > digit.y_max) -> low octave (,)
    # - Dot at baseline following digit -> extension dot (.)
    extension_dots: list[NotationComponent] = []

    for dot in dots:
        dot_xc = dot.bbox.x_center
        dot_yc = dot.bbox.y_center

        # Find closest digit horizontally
        matched_digit = None
        for d in digits:
            if d.bbox.x_min - 4 <= dot_xc <= d.bbox.x_max + 4:
                matched_digit = d
                break

        if matched_digit:
            # Check vertical position relative to matched digit
            if dot_yc < matched_digit.bbox.y_min + 2:
                # Octave dot above
                matched_digit.octave_dots.append(
                    NotationComponent(kind="OCTAVE_HIGH", value="'", bbox=dot.bbox)
                )
            elif dot_yc > matched_digit.bbox.y_max - 2:
                # Octave dot below
                matched_digit.octave_dots.append(
                    NotationComponent(kind="OCTAVE_LOW", value=",", bbox=dot.bbox)
                )
            else:
                # Inside or adjacent -> baseline extension dot
                extension_dots.append(
                    NotationComponent(kind="EXTENSION_DOT", value=".", bbox=dot.bbox)
                )
        else:
            # Standalone dot on baseline -> extension dot
            extension_dots.append(
                NotationComponent(kind="EXTENSION_DOT", value=".", bbox=dot.bbox)
            )

    # 3. Form final note strings with octave markers
    for d in digits:
        octaves_high = [od for od in d.octave_dots if od.kind == "OCTAVE_HIGH"]
        octaves_low = [od for od in d.octave_dots if od.kind == "OCTAVE_LOW"]
        if octaves_high:
            d.value = f"{d.value}{"'" * len(octaves_high)}"
        elif octaves_low:
            d.value = f"{d.value}{"," * len(octaves_low)}"

    # 4. Group all sequential tokens along x-axis
    all_tokens: list[NotationComponent] = []
    all_tokens.extend(digits)
    all_tokens.extend(merged_bars)
    all_tokens.extend(extension_dots)

    all_tokens.sort(key=lambda t: t.bbox.x_min)

    # 5. Wrap beams: for each beam line, wrap contained notes in [...]
    # Also handle nested sixteenth beams if double lines exist
    beams.sort(key=lambda b: b.bbox.x_min)
    beam_spans = [(b.bbox.x_min, b.bbox.x_max) for b in beams]

    # Detect double beams (two beams overlapping horizontally with vertical offset)
    double_beam_spans: list[tuple[int, int]] = []
    for i in range(len(beams)):
        for j in range(i + 1, len(beams)):
            b1, b2 = beams[i], beams[j]
            overlap_x = max(0, min(b1.bbox.x_max, b2.bbox.x_max) - max(b1.bbox.x_min, b2.bbox.x_min))
            if overlap_x >= 12 and abs(b1.bbox.y_center - b2.bbox.y_center) >= 4:
                double_beam_spans.append(
                    (max(b1.bbox.x_min, b2.bbox.x_min), min(b1.bbox.x_max, b2.bbox.x_max))
                )

    # 6. Slur spans
    slur_spans = [(s.bbox.x_min, s.bbox.x_max) for s in slurs]

    # Assemble line string
    tokens_str: list[str] = []
    i = 0
    while i < len(all_tokens):
        t = all_tokens[i]

        # Check if this token starts a slur
        starts_slur = False
        ends_slur = False
        for s_min, s_max in slur_spans:
            if abs(t.bbox.x_min - s_min) <= 10:
                starts_slur = True
            if abs(t.bbox.x_max - s_max) <= 10:
                ends_slur = True

        # Check if inside double beam
        inside_double_beam = any(s_min <= t.bbox.x_center <= s_max for s_min, s_max in double_beam_spans)

        # Check if inside single beam
        matching_beam = None
        for b_min, b_max in beam_spans:
            if b_min - 6 <= t.bbox.x_center <= b_max + 6 and t.kind == "DIGIT":
                matching_beam = (b_min, b_max)
                break

        if matching_beam:
            # Collect all digits under this beam
            beam_group: list[NotationComponent] = []
            while i < len(all_tokens) and matching_beam[0] - 6 <= all_tokens[i].bbox.x_center <= matching_beam[1] + 6:
                if all_tokens[i].kind in ("DIGIT", "EXTENSION_DOT"):
                    beam_group.append(all_tokens[i])
                elif all_tokens[i].kind in ("BAR", "DOUBLE_BAR"):
                    break
                i += 1

            if beam_group:
                group_inner = " ".join(bg.value for bg in beam_group)
                if inside_double_beam:
                    group_str = f"[[{group_inner}]]"
                else:
                    group_str = f"[{group_inner}]"
                if starts_slur:
                    group_str = f"({group_str}"
                tokens_str.append(group_str)
            continue

        token_str = t.value
        if starts_slur:
            token_str = f"({token_str}"
        if ends_slur:
            token_str = f"{token_str})"

        tokens_str.append(token_str)
        i += 1

    notation_line = " ".join(tokens_str)
    # Clean up spacing around bars
    notation_line = re.sub(r"\s*(\|\s*\|?)\s*", r" \1 ", notation_line).strip()
    return notation_line, warnings
