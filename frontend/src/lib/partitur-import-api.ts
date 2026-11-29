import { ApiError, apiUrl, type ApiResponse } from "@/lib/api-client";
import type { PartiturLine } from "@/lib/arrangement-api";

export type PartiturImportResult = {
  status: string;
  notationType?: "staff" | "angka";
  rawFileStorageKey: string;
  originalFilename: string;
  detectedKeySignature: string;
  detectedTimeSignature: string;
  noteCount?: number;
  measureCount?: number;
  systemCount?: number;
  voicesDetected?: string[];
  partiturLines?: PartiturLine[];
  lines: string[];
  rawNotation: string;
  warnings: string[];
};

export async function importPartitur(
  songId: string,
  file: File,
  notationType: "staff" | "angka" = "staff"
): Promise<PartiturImportResult> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("notationType", notationType);

  const response = await fetch(apiUrl(`/api/songs/${songId}/partitur-import`), {
    method: "POST",
    body: formData
  });

  const payload = await readApiResponse<PartiturImportResult>(response);

  if (!response.ok || payload.status === "FAILED") {
    throw new ApiError(payload.errorMessage ?? `Import gagal dengan status ${response.status}`, payload.code);
  }

  return payload.data as PartiturImportResult;
}

async function readApiResponse<T>(response: Response): Promise<ApiResponse<T>> {
  const contentType = response.headers.get("Content-Type") ?? "";
  if (contentType.includes("application/json")) {
    return response.json() as Promise<ApiResponse<T>>;
  }

  return {
    data: null,
    status: "FAILED",
    code: response.status,
    errorMessage: await response.text()
  };
}
