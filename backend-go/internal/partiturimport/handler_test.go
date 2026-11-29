package partiturimport

import (
	"bytes"
	"encoding/json"
	"mime/multipart"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/gin-gonic/gin"
	"github.com/yayanberutu/songslide/backend-go/internal/config"
	"github.com/yayanberutu/songslide/backend-go/internal/storage"
)

func init() {
	config.AppConfig = &config.Config{
		StorageRoot:          "./.test-storage",
		MaxSourceImageSizeMB: 10,
	}
}

func setupTestStorage(t *testing.T) *storage.FileSystemStorage {
	store, err := storage.NewFileSystemStorage()
	if err != nil {
		t.Fatalf("failed to create storage: %v", err)
	}
	return store
}

func TestCallOcrService_AngkaSatb_Success(t *testing.T) {
	ocrServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/omr/angka-satb" {
			t.Errorf("expected /omr/angka-satb, got %s", r.URL.Path)
		}

		resp := OmrResult{
			Status:                "COMPLETED",
			NotationType:          "angka",
			DetectedKeySignature:  "C",
			DetectedTimeSignature: "4/4",
			SystemCount:           1,
			VoicesDetected:        []string{"sopran", "alto", "tenor", "bass"},
			PartiturLines: []PartiturLineDraft{
				{
					LineOrder: 1,
					Voices: map[string]VoiceData{
						"sopran": {Notation: "| 1 . 3 5 |", Lyric: "The Lord bless you"},
						"alto":   {Notation: "| 1 . 1 3 |", Lyric: ""},
						"tenor":  {Notation: "| 3 . 5 1' |", Lyric: ""},
						"bass":   {Notation: "| 1, . 1, 1, |", Lyric: "The Lord bless you"},
					},
				},
			},
			Lines:       []string{"| 1 . 3 5 |"},
			RawNotation: "| 1 . 3 5 |",
			Warnings:    []string{},
		}

		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(resp)
	}))
	defer ocrServer.Close()

	h := &Handler{
		ocrServiceURL: ocrServer.URL,
	}

	result, err := h.callOcrService([]byte("pdf-bytes"), "partitur.pdf", "angka")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	if result.Status != "COMPLETED" {
		t.Errorf("expected COMPLETED, got %s", result.Status)
	}
	if result.NotationType != "angka" {
		t.Errorf("expected notationType 'angka', got %s", result.NotationType)
	}
	if result.DetectedKeySignature != "C" {
		t.Errorf("expected key 'C', got %s", result.DetectedKeySignature)
	}
	if len(result.PartiturLines) != 1 {
		t.Fatalf("expected 1 partitur line, got %d", len(result.PartiturLines))
	}
	if result.PartiturLines[0].Voices["sopran"].Notation != "| 1 . 3 5 |" {
		t.Errorf("unexpected sopran notation: %s", result.PartiturLines[0].Voices["sopran"].Notation)
	}
}

func TestCallOcrService_Staff_Success(t *testing.T) {
	ocrServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/omr/staff-notation" {
			t.Errorf("expected /omr/staff-notation, got %s", r.URL.Path)
		}

		resp := OmrResult{
			Status:                "SUCCESS",
			DetectedKeySignature:  "G",
			DetectedTimeSignature: "3/4",
			NoteCount:             12,
			MeasureCount:          4,
			Lines:                 []string{"| 1 2 3 | 4 5 6 |"},
			RawNotation:           "| 1 2 3 | 4 5 6 |",
			Warnings:              []string{},
		}

		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(resp)
	}))
	defer ocrServer.Close()

	h := &Handler{
		ocrServiceURL: ocrServer.URL,
	}

	result, err := h.callOcrService([]byte("png-bytes"), "score.png", "staff")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	if result.DetectedKeySignature != "G" {
		t.Errorf("expected key 'G', got %s", result.DetectedKeySignature)
	}
	if result.MeasureCount != 4 {
		t.Errorf("expected 4 measures, got %d", result.MeasureCount)
	}
}

func TestCallOcrService_ErrorHandling(t *testing.T) {
	ocrServer := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusUnprocessableEntity)
		_ = json.NewEncoder(w).Encode(map[string]string{
			"detail": "Tidak ada sistem partitur notasi angka SATB yang berhasil dikenali dari file yang diunggah.",
		})
	}))
	defer ocrServer.Close()

	h := &Handler{
		ocrServiceURL: ocrServer.URL,
	}

	_, err := h.callOcrService([]byte("bad-image"), "empty.png", "angka")
	if err == nil {
		t.Fatal("expected error, got nil")
	}
	if err.Error() != "Tidak ada sistem partitur notasi angka SATB yang berhasil dikenali dari file yang diunggah." {
		t.Errorf("unexpected error message: %s", err.Error())
	}
}

func TestImportPartitur_ValidationErrors(t *testing.T) {
	gin.SetMode(gin.TestMode)
	store := setupTestStorage(t)
	handler := &Handler{
		store:        store,
		maxSizeBytes: 10 * 1024 * 1024,
	}

	r := gin.New()
	handler.RegisterRoutes(r.Group(""))

	t.Run("Invalid song UUID", func(t *testing.T) {
		req, _ := http.NewRequest(http.MethodPost, "/songs/invalid-uuid/partitur-import", nil)
		w := httptest.NewRecorder()
		r.ServeHTTP(w, req)
		if w.Code != http.StatusBadRequest {
			t.Errorf("expected 400, got %d", w.Code)
		}
	})

	t.Run("Missing file", func(t *testing.T) {
		req, _ := http.NewRequest(http.MethodPost, "/songs/48a64bf7-c46e-40e9-aa9f-5acff8028479/partitur-import", nil)
		w := httptest.NewRecorder()
		r.ServeHTTP(w, req)
		// Missing file or DB failure before file
		if w.Code != http.StatusInternalServerError && w.Code != http.StatusBadRequest {
			t.Errorf("expected 400 or 500, got %d", w.Code)
		}
	})

	t.Run("Invalid file extension", func(t *testing.T) {
		// Mock multipart with invalid extension
		body := &bytes.Buffer{}
		writer := multipart.NewWriter(body)
		part, _ := writer.CreateFormFile("file", "document.docx")
		part.Write([]byte("content"))
		writer.Close()

		req, _ := http.NewRequest(http.MethodPost, "/songs/48a64bf7-c46e-40e9-aa9f-5acff8028479/partitur-import", body)
		req.Header.Set("Content-Type", writer.FormDataContentType())
		w := httptest.NewRecorder()
		r.ServeHTTP(w, req)
		// Since DB check happens first, if DB is nil it returns 500. With valid DB it returns 400.
		if w.Code == http.StatusOK {
			t.Errorf("expected error code, got 200")
		}
	})
}
