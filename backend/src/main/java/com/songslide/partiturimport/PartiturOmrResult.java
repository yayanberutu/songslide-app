package com.songslide.partiturimport;

import java.util.List;
import java.util.Map;

public record PartiturOmrResult(
        String status,
        String notationType,
        String detectedKeySignature,
        String detectedTimeSignature,
        int noteCount,
        int measureCount,
        int systemCount,
        List<String> voicesDetected,
        List<PartiturLineDraft> partiturLines,
        List<String> lines,
        String rawNotation,
        List<String> warnings
) {
    public record VoiceData(
            String notation,
            String lyric,
            Map<String, String> lyricsByVerse
    ) {}

    public record PartiturLineDraft(
            int lineOrder,
            Map<String, VoiceData> voices
    ) {}
}
