"use client";

import { ChangeEvent, FormEvent, useRef, useState } from "react";
import { importPartitur, type PartiturImportResult } from "@/lib/partitur-import-api";
import type { PartiturLine } from "@/lib/arrangement-api";
import { NotationLine } from "@/components/notation/NotationLine";
import { Button, Field, InlineError, LoadingState, SelectInput } from "@/components/ui";

type PartiturImportModalProps = {
  isOpen: boolean;
  onClose: () => void;
  songId: string;
  onApplyDraft: (lines: string[], voiceId: string, detectedKeySignature: string) => void;
  onApplyMultiVoiceDraft?: (
    partiturLines: PartiturLine[],
    enabledVoices: string[],
    detectedKeySignature: string
  ) => void;
};

const VOICE_OPTIONS = [
  { id: "sopran", label: "Sopran (Melodi)" },
  { id: "alto", label: "Alto" },
  { id: "tenor", label: "Tenor" },
  { id: "bass", label: "Bass" }
];

const VOICE_LABEL_MAP: Record<string, { label: string; badgeClass: string }> = {
  sopran: { label: "Sopran", badgeClass: "bg-emerald-100 text-emerald-800 border-emerald-300" },
  alto: { label: "Alto", badgeClass: "bg-blue-100 text-blue-800 border-blue-300" },
  tenor: { label: "Tenor", badgeClass: "bg-amber-100 text-amber-800 border-amber-300" },
  bass: { label: "Bass", badgeClass: "bg-rose-100 text-rose-800 border-rose-300" }
};

export function PartiturImportModal({
  isOpen,
  onClose,
  songId,
  onApplyDraft,
  onApplyMultiVoiceDraft
}: PartiturImportModalProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [importMode, setImportMode] = useState<"angka" | "staff">("angka");
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PartiturImportResult | null>(null);
  const [targetVoice, setTargetVoice] = useState("sopran");

  if (!isOpen) {
    return null;
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0] ?? null;
    setFile(selected);
    setError(null);
  }

  async function handleConvert(event: FormEvent) {
    event.preventDefault();
    if (!file) {
      setError(
        importMode === "angka"
          ? "Pilih file gambar (PNG/JPG) atau PDF partitur notasi angka terlebih dahulu."
          : "Pilih file gambar (PNG/JPG) atau PDF 1 halaman terlebih dahulu."
      );
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const data = await importPartitur(songId, file, importMode);
      setResult(data);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Terjadi kesalahan saat memproses partitur.";
      setError(message);
    } finally {
      setLoading(false);
    }
  }

  function handleApplySingleVoice() {
    if (!result || result.lines.length === 0) return;
    onApplyDraft(result.lines, targetVoice, result.detectedKeySignature);
    handleReset();
    onClose();
  }

  function handleApplyMultiVoice() {
    if (!result || !result.partiturLines || result.partiturLines.length === 0) return;
    if (onApplyMultiVoiceDraft) {
      const detectedVoices = result.voicesDetected && result.voicesDetected.length > 0
        ? result.voicesDetected
        : ["sopran", "alto", "tenor", "bass"];
      onApplyMultiVoiceDraft(result.partiturLines, detectedVoices, result.detectedKeySignature);
    } else {
      // Fallback to single voice
      onApplyDraft(result.lines, "sopran", result.detectedKeySignature);
    }
    handleReset();
    onClose();
  }

  function handleReset() {
    setFile(null);
    setResult(null);
    setError(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }

  function switchMode(newMode: "angka" | "staff") {
    if (newMode !== importMode) {
      setImportMode(newMode);
      handleReset();
    }
  }

  const isAngkaResult = result && (result.notationType === "angka" || (result.partiturLines && result.partiturLines.length > 0));

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="import-modal-title"
    >
      <div className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-xl bg-white p-6 shadow-2xl">
        <div className="flex items-start justify-between border-b border-zinc-200 pb-3">
          <div>
            <h2 id="import-modal-title" className="text-lg font-bold text-ink-950">
              {importMode === "angka"
                ? "Import Partitur Notasi Angka SATB (OCR)"
                : "Import Partitur Notasi Balok (OMR)"}
            </h2>
            <p className="mt-0.5 text-xs text-ink-500">
              {importMode === "angka"
                ? "Auto-convert partitur paduan suara SATB notasi angka (gambar/PDF) beserta lirik ke draft multi-suara."
                : "Auto-convert partitur notasi balok tercetak 1 suara (gambar/PDF) ke notasi angka."}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
            aria-label="Tutup"
          >
            ✕
          </button>
        </div>

        {/* Mode Switcher Tabs */}
        {!result && (
          <div className="mt-4 flex border-b border-zinc-200">
            <button
              type="button"
              onClick={() => switchMode("angka")}
              className={`border-b-2 px-4 py-2 text-sm font-semibold transition-colors ${
                importMode === "angka"
                  ? "border-indigo-600 text-indigo-600"
                  : "border-transparent text-zinc-500 hover:text-zinc-800"
              }`}
            >
              Notasi Angka SATB (4 Suara + Lirik)
            </button>
            <button
              type="button"
              onClick={() => switchMode("staff")}
              className={`border-b-2 px-4 py-2 text-sm font-semibold transition-colors ${
                importMode === "staff"
                  ? "border-indigo-600 text-indigo-600"
                  : "border-transparent text-zinc-500 hover:text-zinc-800"
              }`}
            >
              Notasi Balok (1 Suara)
            </button>
          </div>
        )}

        <div className="mt-4 space-y-4">
          <InlineError message={error} />

          {!result ? (
            <form onSubmit={handleConvert} className="space-y-4">
              <div className="rounded-lg border-2 border-dashed border-zinc-300 p-6 text-center hover:border-indigo-400">
                <input
                  ref={fileInputRef}
                  type="file"
                  id="partitur-file-upload"
                  accept="image/png,image/jpeg,application/pdf,.png,.jpg,.jpeg,.pdf"
                  onChange={handleFileChange}
                  className="hidden"
                />
                <label
                  htmlFor="partitur-file-upload"
                  className="cursor-pointer space-y-2 block"
                >
                  <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-indigo-50 text-2xl text-indigo-600">
                    🎼
                  </div>
                  <div className="text-sm font-medium text-ink-900">
                    {file ? file.name : "Klik untuk memilih gambar / PDF atau drag & drop file"}
                  </div>
                  <p className="text-xs text-ink-500">
                    {importMode === "angka"
                      ? "Mendukung PNG, JPEG, atau PDF multi-halaman (maksimal 10MB)"
                      : "Mendukung PNG, JPEG, atau PDF 1 halaman (maksimal 10MB)"}
                  </p>
                </label>
              </div>

              <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                <p className="font-semibold">⚠️ Catatan Penggunaan:</p>
                <ul className="mt-1 list-inside list-disc space-y-0.5 text-amber-800">
                  {importMode === "angka" ? (
                    <>
                      <li>Mendukung partitur multi-suara SATB (Sopran, Alto, Tenor, Bass) tercetak beserta lirik.</li>
                      <li>Mendukung banyak sistem SATB dalam 1 halaman serta dokumen PDF multi-halaman.</li>
                      <li>Teks header &quot;&lt;huruf&gt; = do&quot; (misal &quot;C = do&quot;) otomatis menentukan nada dasar (default C jika tidak ada).</li>
                      <li>Mismatch jumlah suku kata lirik vs slot notasi akan ditandai sebagai peringatan.</li>
                    </>
                  ) : (
                    <>
                      <li>Pastikan partitur tercetak rapi dan bertinta kontras (bukan tulisan tangan).</li>
                      <li>Cakupan dibatasi untuk 1 suara monofonik (tanpa lirik/polifoni).</li>
                    </>
                  )}
                </ul>
              </div>

              {loading ? (
                <div className="py-6">
                  <LoadingState
                    label={
                      importMode === "angka"
                        ? "Sedang mengekstrak sistem SATB, simbol notasi angka, dan lirik via CV/OCR pipeline..."
                        : "Sedang mengekstrak simbol musik dengan engine OMR..."
                    }
                  />
                </div>
              ) : (
                <div className="flex justify-end gap-2 pt-2">
                  <Button type="button" variant="secondary" onClick={onClose}>
                    Batal
                  </Button>
                  <Button type="submit" disabled={!file}>
                    {importMode === "angka" ? "Mulai Ekstraksi SATB" : "Mulai Konversi OMR"}
                  </Button>
                </div>
              )}
            </form>
          ) : isAngkaResult && result.partiturLines ? (
            /* Multi-voice Notasi Angka SATB Preview */
            <div className="space-y-4">
              {/* Metadata Badges */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-lg border border-indigo-200 bg-indigo-50/70 p-3">
                  <span className="text-xs font-medium text-indigo-700">Nada Dasar (Key)</span>
                  <p className="text-base font-bold text-indigo-950">
                    {result.detectedKeySignature} = do
                  </p>
                </div>
                <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3">
                  <span className="text-xs font-medium text-zinc-500">Time Signature</span>
                  <p className="text-base font-bold text-zinc-900">
                    {result.detectedTimeSignature}
                  </p>
                </div>
                <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3">
                  <span className="text-xs font-medium text-zinc-500">Sistem Dikenali</span>
                  <p className="text-base font-bold text-zinc-900">
                    {result.systemCount ?? result.partiturLines.length} sistem
                  </p>
                </div>
                <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3">
                  <span className="text-xs font-medium text-zinc-500">Suara Terdeteksi</span>
                  <p className="text-xs font-bold text-zinc-900 mt-1">
                    {(result.voicesDetected ?? ["sopran", "alto", "tenor", "bass"])
                      .map((v) => v.toUpperCase())
                      .join(", ")}
                  </p>
                </div>
              </div>

              {/* Warnings Banner if any */}
              {result.warnings && result.warnings.length > 0 && (
                <div className="rounded-md border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-950">
                  <div className="flex items-start gap-2">
                    <span className="text-base">⚠️</span>
                    <div className="space-y-1">
                      <p className="font-bold">Peringatan Ekstraksi (Mohon Periksa):</p>
                      <ul className="list-inside list-disc space-y-0.5 text-amber-900">
                        {result.warnings.map((warn, wIdx) => (
                          <li key={wIdx}>{warn}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>
              )}

              {/* Converted SATB Systems Preview */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-ink-700">
                    Pratinjau Hasil Draft SATB (Semua Suara &amp; Lirik):
                  </span>
                  <span className="text-xs text-ink-400">
                    {result.partiturLines.length} sistem
                  </span>
                </div>

                <div className="max-h-72 space-y-4 overflow-y-auto rounded-lg border border-zinc-200 bg-zinc-50 p-3">
                  {result.partiturLines.map((line, sysIdx) => (
                    <div
                      key={sysIdx}
                      className="space-y-2 rounded-lg border border-zinc-300 bg-white p-3 shadow-sm"
                    >
                      <div className="border-b border-zinc-100 pb-1 text-xs font-bold text-zinc-600">
                        Sistem #{line.lineOrder}
                      </div>

                      {Object.entries(line.voices).map(([voiceKey, vData]) => {
                        const voiceMeta = VOICE_LABEL_MAP[voiceKey] ?? {
                          label: voiceKey.toUpperCase(),
                          badgeClass: "bg-zinc-100 text-zinc-800 border-zinc-300"
                        };

                        return (
                          <div key={voiceKey} className="space-y-1 border-b border-zinc-50 pb-1.5 last:border-b-0">
                            <div className="flex items-center gap-2">
                              <span
                                className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${voiceMeta.badgeClass}`}
                              >
                                {voiceMeta.label}
                              </span>
                              <div className="font-mono text-xs text-zinc-700">
                                {vData.notation || <span className="italic text-zinc-400">(kosong)</span>}
                              </div>
                            </div>

                            {vData.notation && (
                              <div className="pl-14">
                                <NotationLine notation={vData.notation} />
                              </div>
                            )}

                            {vData.lyric && (
                              <div className="pl-14 text-xs italic text-indigo-900">
                                💬 {vData.lyric}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  ))}
                </div>
              </div>

              {/* Action Buttons */}
              <div className="flex items-center justify-between border-t border-zinc-200 pt-4">
                <Button type="button" variant="secondary" onClick={handleReset}>
                  Unggah File Lain
                </Button>
                <div className="flex gap-2">
                  <Button type="button" variant="secondary" onClick={onClose}>
                    Batal
                  </Button>
                  <Button type="button" onClick={handleApplyMultiVoice}>
                    Terapkan ke Semua Suara (Draft)
                  </Button>
                </div>
              </div>
            </div>
          ) : (
            /* Single-voice Staff Notation Preview */
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                <div className="rounded-lg border border-indigo-200 bg-indigo-50/70 p-3">
                  <span className="text-xs font-medium text-indigo-700">Key Signature</span>
                  <p className="text-base font-bold text-indigo-950">
                    {result.detectedKeySignature}
                  </p>
                </div>
                <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3">
                  <span className="text-xs font-medium text-zinc-500">Time Signature</span>
                  <p className="text-base font-bold text-zinc-900">
                    {result.detectedTimeSignature}
                  </p>
                </div>
                <div className="col-span-2 rounded-lg border border-zinc-200 bg-zinc-50 p-3 sm:col-span-1">
                  <span className="text-xs font-medium text-zinc-500">Simbol Dikenali</span>
                  <p className="text-base font-bold text-zinc-900">
                    {result.noteCount ?? 0} nada ({result.measureCount ?? 0} birama)
                  </p>
                </div>
              </div>

              {/* Warning Banner */}
              <div className="rounded-md border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-950">
                <div className="flex items-start gap-2">
                  <span className="text-base">⚠️</span>
                  <div className="space-y-1">
                    <p className="font-bold">Mohon Verifikasi Hasil Konversi!</p>
                    <p className="leading-relaxed text-amber-900">
                      Hasil konversi otomatis OMR dapat mengandung kesalahan not atau ritme.
                      Pastikan nada dasar (<strong>{result.detectedKeySignature}</strong>) sesuai
                      dengan partitur asli.
                    </p>
                  </div>
                </div>
              </div>

              {/* Converted Lines Preview */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-ink-700">
                    Pratinjau Hasil Notasi Angka (Draft):
                  </span>
                  <span className="text-xs text-ink-400">
                    {result.lines.length} baris
                  </span>
                </div>

                <div className="max-h-56 space-y-2 overflow-y-auto rounded-lg border border-zinc-200 bg-zinc-50 p-3">
                  {result.lines.map((line, idx) => (
                    <div key={idx} className="space-y-1 rounded border border-zinc-200 bg-white p-2">
                      <div className="font-mono text-xs text-zinc-700">{line}</div>
                      <div className="pt-1">
                        <NotationLine notation={line} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Voice Selection */}
              <div className="max-w-xs">
                <Field label="Terapkan ke Suara (Voice)">
                  <SelectInput
                    value={targetVoice}
                    onChange={(e) => setTargetVoice(e.target.value)}
                  >
                    {VOICE_OPTIONS.map((opt) => (
                      <option key={opt.id} value={opt.id}>
                        {opt.label}
                      </option>
                    ))}
                  </SelectInput>
                </Field>
              </div>

              {/* Action Buttons */}
              <div className="flex items-center justify-between border-t border-zinc-200 pt-4">
                <Button type="button" variant="secondary" onClick={handleReset}>
                  Unggah File Lain
                </Button>
                <div className="flex gap-2">
                  <Button type="button" variant="secondary" onClick={onClose}>
                    Batal
                  </Button>
                  <Button type="button" onClick={handleApplySingleVoice}>
                    Terapkan ke Editor (Draft)
                  </Button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
