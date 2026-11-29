from __future__ import annotations

import re


KEY_PATTERN = re.compile(
    r"(?:^|[\s;,|\n])(?:1|do)\s*=\s*([A-Ga-g](?:es|is)?[#b]?)|(?:^|[\s;,|\n])([A-Ga-g](?:es|is)?[#b]?)\s*=\s*(?:do|1)",
    re.IGNORECASE,
)

TIME_PATTERN = re.compile(
    r"(\b[2346]/[248]\b|\b[2346]\s*ketuk\b)",
    re.IGNORECASE,
)


def normalize_key_signature(key_str: str) -> str:
    key_str = key_str.strip()
    if not key_str:
        return "C"

    first_char = key_str[0].upper()
    rest = key_str[1:].lower()

    if rest in ("es", "is"):
        return f"{first_char}{rest}"
    elif rest in ("b", "#"):
        return f"{first_char}{rest}"
    elif rest == "":
        return first_char

    return f"{first_char}{rest}"


def parse_header_text(text: str) -> tuple[str, str]:
    """Parses header text to extract detectedKeySignature and detectedTimeSignature.
    Defaults to 'C' for key signature and '4/4' for time signature."""
    detected_key = "C"
    detected_time = "4/4"

    key_match = KEY_PATTERN.search(text)
    if key_match:
        matched_val = key_match.group(1) or key_match.group(2)
        if matched_val:
            detected_key = normalize_key_signature(matched_val)

    time_match = TIME_PATTERN.search(text)
    if time_match:
        raw_time = time_match.group(1).lower()
        if "ketuk" in raw_time:
            digits = re.findall(r"\d+", raw_time)
            if digits:
                detected_time = f"{digits[0]}/4"
        else:
            detected_time = raw_time

    return detected_key, detected_time
