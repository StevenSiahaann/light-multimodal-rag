import { ChevronLeft, ChevronRight, Eye, FileText, ScanSearch, Sparkles } from 'lucide-react';
import { TactileSelect } from '@/components/ui/TactileSelect';
import { useDocumentDetail, useDocuments } from '@/state/useLexQueries';
import { useWorkbenchStore } from '@/state/useWorkbenchStore';
import type { VisualElementDto } from '@/types/api';

const CATEGORY_LABELS: Record<VisualElementDto['category'], string> = {
  garuda_emblem: 'Lambang Garuda',
  letterhead: 'Kop Peraturan',
  table: 'Tabel Terstruktur',
  diagram_flowchart: 'Bagan / Skema',
  signature_block: 'Tanda Tangan',
  official_stamp: 'Stempel Basah',
  salinan_seal: 'Pengesahan Salinan',
  marginal_layout: 'Tata Letak',
};

export function ScannedPageInspector() {
  const {
    selectedDocId,
    selectedPageNumber,
    highlightedBbox,
    highlightedLabel,
    inspectorTab,
    selectDocumentPage,
    setInspectorTab,
    clearHighlight,
    setRoute,
  } = useWorkbenchStore();

  const { data: docsEnv } = useDocuments();
  const docs = docsEnv?.data ?? [];
  const effectiveDocId = selectedDocId ?? docs[0]?.doc_id ?? null;

  const { data: detailEnv, isLoading } = useDocumentDetail(effectiveDocId);
  const detail = detailEnv?.data;

  if (!effectiveDocId || docs.length === 0) {
    return (
      <div className="flex h-full flex-col items-center justify-center bg-[var(--surface-well)] p-8 text-center">
        <ScanSearch className="h-10 w-10 text-[var(--ink-secondary)]" />
        <h3 className="mt-3 font-[family-name:var(--font-editorial)] text-2xl text-[var(--ink-primary)]">
          Meja Inspeksi Halaman Scan Kosong
        </h3>
        <p className="mt-1.5 max-w-sm text-sm text-[var(--ink-secondary)]">
          Ingest sampel <strong>Perpres Nomor 76 Tahun 2013</strong> atau unggah PDF peraturan hasil
          scan untuk memeriksa citra halaman asli, stempel, kop Garuda, dan perbandingan OCR.
        </p>
        <button
          type="button"
          onClick={() => setRoute('library')}
          className="tactile-btn-primary mt-5 rounded-lg px-4 py-2.5 text-sm font-semibold"
        >
          Buka Pustaka & Ingest Sampel
        </button>
      </div>
    );
  }

  if (isLoading || !detail) {
    return (
      <div className="space-y-4 bg-[var(--surface-well)] p-6">
        <div className="h-8 w-2/3 animate-pulse rounded-lg bg-[#E4E2DA]" />
        <div className="h-[460px] w-full animate-pulse rounded-xl bg-[#E4E2DA]" />
      </div>
    );
  }

  const totalPages = detail.summary.total_pages;
  const safePageNum = Math.min(Math.max(1, selectedPageNumber), totalPages);
  const currentPage =
    detail.pages.find((p) => p.page_number === safePageNum) ?? detail.pages[0];
  const pageChunks = detail.chunks.filter((c) => c.page_number === safePageNum);

  return (
    <div className="flex h-full flex-col bg-[var(--surface-well)]">
      {/* Document Selector & Page Stepper Header */}
      <div className="border-b border-[var(--border-subtle)] bg-[var(--surface-sheet)] px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <TactileSelect
            ariaLabel="Pilih dokumen hukum"
            value={effectiveDocId}
            showDocIcon
            className="max-w-[270px] flex-1"
            menuWidthClass="min-w-[300px]"
            options={docs.map((d) => ({
              value: d.doc_id,
              label: d.title || d.filename,
              subtitle: d.about || d.filename,
              badge: `${d.total_pages} hal · ${d.visual_element_count} visual`,
            }))}
            onChange={(docId) => selectDocumentPage(docId, 1, null, null)}
          />

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={safePageNum <= 1}
              onClick={() => selectDocumentPage(effectiveDocId, safePageNum - 1, null, null)}
              aria-label="Halaman sebelumnya"
              className="rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-sheet)] p-1.5 disabled:opacity-40"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <span className="tabular-nums rounded-lg bg-[var(--surface-well)] px-2.5 py-1 font-mono text-xs font-semibold">
              HAL. {String(safePageNum).padStart(2, '0')} / {String(totalPages).padStart(2, '0')}
            </span>
            <button
              type="button"
              disabled={safePageNum >= totalPages}
              onClick={() => selectDocumentPage(effectiveDocId, safePageNum + 1, null, null)}
              aria-label="Halaman berikutnya"
              className="rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-sheet)] p-1.5 disabled:opacity-40"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Sub-Tabs */}
        <div role="tablist" className="mt-3 flex gap-1.5">
          <button
            role="tab"
            type="button"
            aria-selected={inspectorTab === 'scan'}
            onClick={() => setInspectorTab('scan')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              inspectorTab === 'scan'
                ? 'bg-[var(--accent-bg)] text-white'
                : 'bg-[var(--surface-well)] text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]'
            }`}
          >
            <Eye className="h-3.5 w-3.5" />
            Citra Scan & Visual ({currentPage?.visual_elements.length ?? 0})
          </button>
          <button
            role="tab"
            type="button"
            aria-selected={inspectorTab === 'ocr_diff'}
            onClick={() => setInspectorTab('ocr_diff')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              inspectorTab === 'ocr_diff'
                ? 'bg-[var(--accent-bg)] text-white'
                : 'bg-[var(--surface-well)] text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]'
            }`}
          >
            <Sparkles className="h-3.5 w-3.5" />
            VLM vs OCR Rusak
          </button>
          <button
            role="tab"
            type="button"
            aria-selected={inspectorTab === 'clauses'}
            onClick={() => setInspectorTab('clauses')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              inspectorTab === 'clauses'
                ? 'bg-[var(--accent-bg)] text-white'
                : 'bg-[var(--surface-well)] text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]'
            }`}
          >
            <FileText className="h-3.5 w-3.5" />
            Klausul ({pageChunks.length})
          </button>
        </div>
      </div>

      {/* Inspector Body */}
      <div className="flex-1 overflow-y-auto p-4">
        {currentPage && inspectorTab === 'scan' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between text-xs text-[var(--ink-secondary)]">
              <span>{currentPage.page_summary}</span>
              <span className="tabular-nums shrink-0 font-mono">
                Derau OCR Bawaan: {currentPage.ocr_noise_score.toFixed(3)}
              </span>
            </div>

            {highlightedLabel && (
              <div className="flex items-center justify-between rounded-lg border border-[#9CD8CF] bg-[var(--accent-tint)] px-3 py-2 text-xs text-[var(--accent-tint-text)]">
                <span className="font-medium">Sorotan Bukti: {highlightedLabel}</span>
                <button
                  type="button"
                  onClick={clearHighlight}
                  className="font-mono underline"
                >
                  Hapus sorotan
                </button>
              </div>
            )}

            {/* Scanned Page Paper Sheet with Normalized 0..1000 Bounding Box Overlays */}
            <div className="relative mx-auto overflow-hidden rounded-xl border border-[var(--border-strong)] bg-white shadow-sm">
              <img
                src={currentPage.image_url}
                alt={`Scan Halaman ${currentPage.page_number} — ${detail.summary.title}`}
                className="block h-auto w-full select-none"
              />

              {/* All detected visual element bounding boxes */}
              {currentPage.visual_elements.map((vis) => {
                if (!vis.bbox) return null;
                const isFocused =
                  highlightedBbox &&
                  highlightedBbox.ymin === vis.bbox.ymin &&
                  highlightedBbox.xmin === vis.bbox.xmin;
                return (
                  <button
                    key={vis.element_id}
                    type="button"
                    title={`${vis.label}: ${vis.description}`}
                    onClick={() =>
                      selectDocumentPage(effectiveDocId, safePageNum, vis.bbox, vis.label)
                    }
                    style={{
                      top: `${vis.bbox.ymin / 10}%`,
                      left: `${vis.bbox.xmin / 10}%`,
                      height: `${(vis.bbox.ymax - vis.bbox.ymin) / 10}%`,
                      width: `${(vis.bbox.xmax - vis.bbox.xmin) / 10}%`,
                    }}
                    className={`absolute rounded border-2 transition-all ${
                      isFocused
                        ? 'border-[#B45309] bg-[#F59E0B]/20 ring-2 ring-[#B45309]'
                        : 'border-[#0F6B63] bg-[#0F6B63]/10 hover:bg-[#0F6B63]/20'
                    }`}
                  >
                    <span className="sr-only">{vis.label}</span>
                  </button>
                );
              })}
            </div>

            {/* Extracted Visual Elements Cards */}
            {currentPage.visual_elements.length > 0 && (
              <div className="space-y-2.5">
                <h4 className="font-mono text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
                  Elemen Visual Terdeteksi pada Halaman Ini
                </h4>
                {currentPage.visual_elements.map((vis) => (
                  <div
                    key={vis.element_id}
                    onClick={() =>
                      selectDocumentPage(effectiveDocId, safePageNum, vis.bbox, vis.label)
                    }
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        selectDocumentPage(effectiveDocId, safePageNum, vis.bbox, vis.label);
                      }
                    }}
                    className="flex gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-sheet)] p-3 hover:border-[var(--border-strong)]"
                  >
                    {vis.crop_url && (
                      <img
                        src={vis.crop_url}
                        alt={vis.label}
                        className="h-16 w-20 shrink-0 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-well)] object-contain"
                      />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="rounded bg-[var(--accent-tint)] px-2 py-0.5 font-mono text-[11px] font-semibold text-[var(--accent-tint-text)]">
                          {CATEGORY_LABELS[vis.category] ?? vis.category}
                        </span>
                        <span className="truncate text-sm font-semibold text-[var(--ink-primary)]">
                          {vis.label}
                        </span>
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-[var(--ink-secondary)]">
                        {vis.description}
                      </p>
                      {vis.extracted_text && (
                        <div className="mt-1.5 rounded bg-[var(--surface-well)] px-2 py-1 font-mono text-[11px] text-[var(--ink-primary)]">
                          {vis.extracted_text}
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {currentPage && inspectorTab === 'ocr_diff' && (
          <div className="grid gap-3 md:grid-cols-2">
            <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-sheet)] p-3.5">
              <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2">
                <span className="text-xs font-semibold text-[var(--accent-text)]">
                  Rekonstruksi Multimodal VLM ({currentPage.extraction_method})
                </span>
                <span className="font-mono text-[11px] text-[var(--ink-secondary)]">BERSIH</span>
              </div>
              <pre className="mt-2.5 whitespace-pre-wrap font-sans text-xs leading-relaxed text-[var(--ink-primary)]">
                {currentPage.clean_markdown_text || '(Kosong)'}
              </pre>
            </div>

            <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-sheet)] p-3.5">
              <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2">
                <span className="text-xs font-semibold text-[#9A3412]">
                  Teks OCR Bawaan PDF (`pypdf.extract_text()`)
                </span>
                <span className="tabular-nums font-mono text-[11px] text-[#9A3412]">
                  DERAU {currentPage.ocr_noise_score.toFixed(3)}
                </span>
              </div>
              <pre className="mt-2.5 whitespace-pre-wrap font-mono text-[11px] leading-relaxed text-[var(--ink-secondary)]">
                {currentPage.raw_embedded_ocr || '(Tidak ada lapisan teks bawaan pada scan ini)'}
              </pre>
            </div>
          </div>
        )}

        {inspectorTab === 'clauses' && (
          <div className="space-y-2.5">
            {pageChunks.map((chunk) => (
              <div
                key={chunk.chunk_id}
                className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-sheet)] p-3.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-xs text-[var(--accent-text)]">
                    {chunk.citation_label}
                  </span>
                  <span className="rounded bg-[var(--surface-well)] px-2 py-0.5 font-mono text-[11px] text-[var(--ink-secondary)]">
                    {chunk.clause_type}
                  </span>
                </div>
                <pre className="mt-2 whitespace-pre-wrap font-sans text-xs leading-relaxed text-[var(--ink-primary)]">
                  {chunk.text}
                </pre>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

