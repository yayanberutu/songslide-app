from __future__ import annotations

import re


def split_lyric_syllables(text: str) -> list[str]:
    """Splits lyric text into individual syllables based on whitespace and hyphens."""
    source = text.strip()
    if not source:
        return []

    tokens = re.split(r"[\s-]+", source)
    return [t.strip() for t in tokens if t.strip()]


def count_notation_slots_from_string(notation: str) -> int:
    """Counts lyric slots in a notasi angka string according to SongSlide's notation-parser rules:
    - Each note degree (1-7) counts as 1 slot.
    - Each slur (...) counts as 1 slot.
    - Rests (0), bar lines (|, ||), and extension dots (.) count as 0 slots.
    - Beams [...] count as the sum of their contents' slots.
    """
    total_slots = 0
    i = 0
    n = len(notation)

    while i < n:
        ch = notation[i]

        if ch.isspace():
            i += 1
            continue

        if ch == "(":
            # Slur group: entire group occupies exactly 1 lyric slot
            depth = 1
            i += 1
            while i < n and depth > 0:
                if notation[i] == "(":
                    depth += 1
                elif notation[i] == ")":
                    depth -= 1
                i += 1
            total_slots += 1
            continue

        if ch in ("|", "[", "]"):
            i += 1
            continue

        if ch == ".":
            # Extension dot
            i += 1
            continue

        if ch == "0":
            # Rest token
            i += 1
            continue

        if ch in "1234567":
            total_slots += 1
            # Skip any accidental, octave markers, hold marks, etc. attached to this note
            i += 1
            while i < n and notation[i] in ("'", ",", "#", "b", "-", "^", "/"):
                i += 1
            continue

        i += 1

    return total_slots


def check_lyric_alignment(
    notation: str,
    lyric: str,
    voice_label: str,
    system_idx: int,
) -> str | None:
    """Checks whether the number of lyric syllables matches the note slots in the notation.
    Returns a warning string if there is a mismatch and lyric is non-empty, otherwise None."""
    clean_lyric = lyric.strip()
    if not clean_lyric:
        return None

    syllables = split_lyric_syllables(clean_lyric)
    slots = count_notation_slots_from_string(notation)

    if len(syllables) != slots:
        return (
            f"Mismatch lirik suara {voice_label} pada sistem {system_idx}: "
            f"terdeteksi {len(syllables)} suku kata untuk {slots} slot notasi."
        )

    return None
