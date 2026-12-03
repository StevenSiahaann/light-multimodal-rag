import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, FileUp, Globe, Loader2, Sparkles } from 'lucide-react';
import {
  useDocuments,
  useIngestJobStatus,
  useIngestSampleMutation,
  useIngestUrlMutation,
  useSystemConfig,
  useUploadPdfMutation,
} from '@/state/useLexQueries';
import { useWorkbenchStore } from '@/state/useWorkbenchStore';

export function LibraryIngestView() {
  const [jdihUrl, setJdihUrl] = useState(
    'https://peraturan.bpk.go.id/Download/262265/Perpres%2076%202013.pdf',
  );
  const [useVision, setUseVision] = useState(true);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const qc = useQueryClient();

  const { data: sysEnv } = useSystemConfig();
  const { data: docsEnv, isLoading } = useDocuments();
  const { data: jobEnv } = useIngestJobStatus(activeJobId);
  const sampleMut = useIngestSampleMutation();
  const uploadMut = useUploadPdfMutation();
  const urlMut = useIngestUrlMutation();
  const { selectDocumentPage, setRoute } = useWorkbenchStore();

  const docs = docsEnv?.data ?? [];
  const sys = sysEnv?.data;
  const activeJob = jobEnv?.data ?? null;
  const jobRunning = Boolean(
    activeJobId && (!activeJob || (activeJob.stage !== 'READY' && activeJob.stage !== 'FAILED')),
  );
  const anyBusy =
    sampleMut.isPending || uploadMut.isPending || urlMut.isPending || jobRunning;
  const activeError = sampleMut.error ?? uploadMut.error ?? urlMut.error;

  useEffect(() => {
    if (activeJob?.stage === 'READY' && activeJob.doc_id) {
      void qc.invalidateQueries({ queryKey: ['documents'] });
      void qc.invalidateQueries({ queryKey: ['knowledge-graph'] });
      selectDocumentPage(activeJob.doc_id, 1, null, null);
    }
  }, [activeJob?.stage, activeJob?.doc_id, qc, selectDocumentPage]);

  async function handleSampleIngest(forceReingest = false) {
    const res = await sampleMut.mutateAsync({
      forceReingest,
      useVisionModel: useVision,
    });
    setActiveJobId(res.data.job_id);
  }

  async function handleFileSelect(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const res = await uploadMut.mutateAsync({ file, useVisionModel: useVision });
    setActiveJobId(res.data.job_id);
    e.target.value = '';
  }

  async function handleUrlSubmit(e: FormEvent) {
    e.preventDefault();
    if (!jdihUrl.trim()) return;
    const res = await urlMut.mutateAsync({
      url: jdihUrl.trim(),
      useVisionModel: useVision,
    });
    setActiveJobId(res.data.job_id);
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-6 py-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <h1 className="font-[family-name:var(--font-editorial)] text-3xl text-[var(--ink-primary)]">
            Pustaka Peraturan &amp; Pipeline Ekstraksi Scan
          </h1>
          <p className="mt-1 text-sm text-[var(--ink-secondary)]">
            Rasterisasi 200 DPI (`pypdfium2`), ekstraksi teks &amp; bukti visual VLM, pemecahan
            hierarki Pasal/Ayat Indonesia, serta indeksasi graf LightRAG.
          </p>
        </div>

        <label className="inline-flex items-center gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-sheet)] px-3 py-2 text-xs font-medium">
          <input
            type="checkbox"
            checked={useVision}
            onChange={(e) => setUseVision(e.target.checked)}
            className="h-4 w-4 accent-[#0F6B63]"
          />
          Gunakan Ekstraksi Vision-LLM (`{sys?.vision_model ?? 'gemini-3.5-flash'}`)
        </label>
      </div>

      {activeJob && (
        <div className="rounded-xl border border-[var(--border-strong)] bg-[var(--surface-sheet)] p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="font-semibold text-[var(--ink-primary)]">
              Progres Ekstraksi: <span className="font-mono">{activeJob.filename}</span>
            </div>
            <span className="tabular-nums font-mono font-semibold text-[var(--accent-text)]">
              {activeJob.stage}
              {activeJob.total_pages > 0
                ? ` · ${activeJob.completed_pages}/${activeJob.total_pages} halaman`
                : ''}
            </span>
          </div>
          {activeJob.total_pages > 0 && (
            <div className="mt-2.5 h-2 w-full overflow-hidden rounded-full bg-[var(--surface-well)]">
              <div
                className="h-full bg-[var(--accent-bg)] transition-all duration-200"
                style={{
                  width: `${Math.round((activeJob.completed_pages / activeJob.total_pages) * 100)}%`,
                }}
              />
            </div>
          )}
          {activeJob.error && (
            <p className="mt-2 text-xs text-[var(--danger-text)]">{activeJob.error}</p>
          )}
        </div>
      )}

      {!sys?.provider_configured && useVision && (
        <div className="rounded-xl border border-[#E5C687] bg-[var(--amber-tint)] p-4 text-xs text-[#7A3B00]">
          <strong>API Key Provider Belum Aktif:</strong> Isi `GEMINI_API_KEY` di berkas `.env` (atau
          ubah `LLM_PROVIDER=local_openai` untuk memakai server LiteLLM/Ollama lokal). Anda tetap
          dapat menonaktifkan centang Vision-LLM di kanan atas untuk menguji fallback OCR lokal.
        </div>
      )}

      {activeError && (
        <div
          role="alert"
          className="rounded-xl border border-[#F0B4AE] bg-[var(--danger-tint)] p-4 text-xs text-[var(--danger-text)]"
        >
          <strong>Ekstraksi tertahan:</strong> {activeError.message}
        </div>
      )}

      {/* Three Solid Ingestion Cards */}
      <div className="grid gap-4 md:grid-cols-3">
        {/* 1. One-Click Sample Perpres 76/2013 */}
        <div className="flex flex-col justify-between rounded-xl border border-[var(--border-strong)] bg-[var(--surface-sheet)] p-5">
          <div>
            <div className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--accent-text)]">
              Dokumen Sampel Utama
            </div>
            <h2 className="mt-1 font-[family-name:var(--font-editorial)] text-2xl">
              Perpres Nomor 76 Tahun 2013
            </h2>
            <p className="mt-1.5 text-xs leading-relaxed text-[var(--ink-secondary)]">
              14 halaman scan JDIH BPK tentang Pengelolaan Pengaduan Pelayanan Publik (kop Garuda,
              21 Pasal, tanda tangan &amp; stempel Sekretariat Kabinet).
            </p>
          </div>
          <div className="mt-5 flex flex-wrap gap-2">
            <button
              type="button"
              disabled={anyBusy}
              onClick={() => void handleSampleIngest(false)}
              className="tactile-btn-primary inline-flex flex-1 items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-xs font-semibold disabled:opacity-50"
            >
              {sampleMut.isPending ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Mengekstrak 14 Hal...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Ingest Perpres 76/2013
                </>
              )}
            </button>
          </div>
        </div>

        {/* 2. Upload Local Scanned PDF */}
        <div className="flex flex-col justify-between rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-sheet)] p-5">
          <div>
            <div className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
              Unggah Berkas Lokal
            </div>
            <h2 className="mt-1 font-[family-name:var(--font-editorial)] text-2xl">
              PDF Hukum Hasil Scan
            </h2>
            <p className="mt-1.5 text-xs leading-relaxed text-[var(--ink-secondary)]">
              Unggah UU, PP, Perpres, Permen, atau Perda dalam bentuk PDF pindaian (maks.{' '}
              {sys?.render_dpi ?? 200} DPI render, validasi header `%PDF-` &amp; dedup SHA-256).
            </p>
          </div>
          <div className="mt-5">
            <input
              ref={fileInputRef}
              type="file"
              accept="application/pdf,.pdf"
              onChange={(e) => void handleFileSelect(e)}
              className="hidden"
            />
            <button
              type="button"
              disabled={anyBusy}
              onClick={() => fileInputRef.current?.click()}
              className="tactile-btn-secondary inline-flex w-full items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-xs font-semibold disabled:opacity-50"
            >
              {uploadMut.isPending ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Mengunggah &amp; Memproses...
                </>
              ) : (
                <>
                  <FileUp className="h-4 w-4" />
                  Pilih Berkas PDF Scan
                </>
              )}
            </button>
          </div>
        </div>

        {/* 3. Ingest from Allowlisted JDIH URL */}
        <form
          onSubmit={(e) => void handleUrlSubmit(e)}
          className="flex flex-col justify-between rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-sheet)] p-5"
        >
          <div>
            <div className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
              Tautan Resmi JDIH (SSRF-Guarded)
            </div>
            <h2 className="mt-1 font-[family-name:var(--font-editorial)] text-2xl">
              Unduh Langsung via URL
            </h2>
            <input
              type="url"
              value={jdihUrl}
              onChange={(e) => setJdihUrl(e.target.value)}
              aria-label="URL PDF JDIH"
              className="mt-2.5 w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface-canvas)] px-3 py-2 font-mono text-xs"
            />
          </div>
          <button
            type="submit"
            disabled={anyBusy}
            className="tactile-btn-secondary mt-4 inline-flex w-full items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-xs font-semibold disabled:opacity-50"
          >
            {urlMut.isPending ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Mengunduh &amp; Mengekstrak...
              </>
            ) : (
              <>
                <Globe className="h-4 w-4" />
                Ingest dari URL JDIH
              </>
            )}
          </button>
        </form>
      </div>

      {/* Double-Ruled Document Ledger Table (inspired by toko-berkah) */}
      <div className="overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-sheet)]">
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-5 py-3.5">
          <h3 className="font-semibold text-sm text-[var(--ink-primary)]">
            Buku Induk Dokumen Terindeks
          </h3>
          <span className="tabular-nums font-mono text-xs text-[var(--ink-secondary)]">
            Total: {docs.length} dokumen
          </span>
        </div>

        {isLoading ? (
          <div className="p-6 text-sm text-[var(--ink-secondary)]">Memuat daftar dokumen...</div>
        ) : docs.length === 0 ? (
          <div className="p-8 text-center text-sm text-[var(--ink-secondary)]">
            Belum ada dokumen yang diindeks. Klik <strong>Ingest Perpres 76/2013</strong> di atas
            untuk memulai.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] bg-[var(--surface-well)] font-mono uppercase text-[var(--ink-secondary)]">
                  <th className="px-5 py-3">Judul Peraturan</th>
                  <th className="px-4 py-3 text-right">Halaman</th>
                  <th className="px-4 py-3 text-right">Klausul</th>
                  <th className="px-4 py-3 text-right">Elemen Visual</th>
                  <th className="px-4 py-3 text-right">Derau OCR Asli</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)] border-b-4 border-double border-[var(--border-strong)]">
                {docs.map((doc) => (
                  <tr key={doc.doc_id} className="hover:bg-[var(--surface-canvas)]">
                    <td className="px-5 py-3.5">
                      <div className="font-semibold text-sm text-[var(--ink-primary)]">
                        {doc.title}
                      </div>
                      <div className="mt-0.5 text-[var(--ink-secondary)]">
                        {doc.about || doc.filename}
                      </div>
                    </td>
                    <td className="tabular-nums px-4 py-3.5 text-right font-mono">
                      {doc.total_pages}
                    </td>
                    <td className="tabular-nums px-4 py-3.5 text-right font-mono">
                      {doc.chunk_count}
                    </td>
                    <td className="tabular-nums px-4 py-3.5 text-right font-mono font-semibold text-[var(--accent-text)]">
                      {doc.visual_element_count}
                    </td>
                    <td className="tabular-nums px-4 py-3.5 text-right font-mono">
                      {doc.average_ocr_noise.toFixed(3)}
                    </td>
                    <td className="px-4 py-3.5">
                      <span className="inline-flex items-center gap-1 font-mono font-semibold text-[var(--accent-text)]">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {doc.status}
                      </span>
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <button
                        type="button"
                        onClick={() => {
                          selectDocumentPage(doc.doc_id, 1, null, null);
                          setRoute('workspace');
                        }}
                        className="tactile-btn-secondary rounded-lg px-3 py-1.5 font-semibold"
                      >
                        Inspeksi &amp; Tanya
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

