from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class VoiceData(BaseModel):
    notation: str = ""
    lyric: str = ""
    lyricsByVerse: dict[str, str] = Field(default_factory=dict)


class PartiturLineDraft(BaseModel):
    lineOrder: int
    voices: dict[str, VoiceData] = Field(default_factory=dict)


class AngkaSatbOmrResponse(BaseModel):
    status: str = "COMPLETED"
    notationType: str = "angka"
    detectedKeySignature: str = "C"
    detectedTimeSignature: str = "4/4"
    systemCount: int = 0
    voicesDetected: list[str] = Field(default_factory=lambda: ["sopran", "alto", "tenor", "bass"])
    partiturLines: list[PartiturLineDraft] = Field(default_factory=list)
    lines: list[str] = Field(default_factory=list)
    rawNotation: str = ""
    warnings: list[str] = Field(default_factory=list)
