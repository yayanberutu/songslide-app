package com.songslide.partiturimport;

import java.util.List;

public record PartiturImportResponse(
        String status,
        String notationType,
        String rawFileStorageKey,
        String originalFilename,
        String detectedKeySignature,
        String detectedTimeSignature,
        int noteCount,
        int measureCount,
        int systemCount,
        List<String> voicesDetected,
        List<PartiturOmrResult.PartiturLineDraft> partiturLines,
        List<String> lines,
        String rawNotation,
        List<String> warnings
) {
}
