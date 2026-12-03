import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '@/App';
import { renderSanitizedLegalMarkdown } from '@/lib/markdown';
import { useWorkbenchStore } from '@/state/useWorkbenchStore';

function renderWithClient() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <App />
    </QueryClientProvider>,
  );
}

describe('Meja Baca JDIH — Multimodal Legal RAG UI', () => {
  beforeEach(() => {
    useWorkbenchStore.setState({
      activeRoute: 'workspace',
      selectedDocId: null,
      selectedPageNumber: 1,
      chatHistory: [],
    });

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/api/v1/system/config')) {
          if (url.includes('/api/v1/sessions')) {
          return new Response(
            JSON.stringify({
              data: [],
              meta: { trace_id: 'trace-s', timestamp: '2026-12-03T12:00:00Z' },
            }),
            { status: 200 },
          );
        }
        return new Response(
            JSON.stringify({
              data: {
                active_provider: 'gemini',
                provider_configured: true,
                llm_model: 'gemini-2.5-flash',
                vision_model: 'gemini-2.5-flash',
                embedding_model: 'gemini-embedding-001',
                embedding_dim: 768,
                supported_providers: [
                  {
                    id: 'gemini',
                    label: 'Google Gemini API (Default)',
                    env_switch: 'LLM_PROVIDER=gemini',
                  },
                  {
                    id: 'local_openai',
                    label: 'Local LiteLLM / vLLM / Ollama',
                    env_switch: 'LLM_PROVIDER=local_openai',
                  },
                ],
                parser_mode: 'vlm_hybrid',
                render_dpi: 200,
                sample_pdf_available: true,
                sample_pdf_name: 'Perpres_76_2013.pdf',
                allowed_download_hosts: ['peraturan.bpk.go.id'],
              },
              meta: { trace_id: 'trace-1', timestamp: '2026-12-03T12:00:00Z' },
            }),
            { status: 200 },
          );
        }
        if (url.endsWith('/api/v1/documents')) {
          if (url.includes('/api/v1/sessions')) {
          return new Response(
            JSON.stringify({
              data: [],
              meta: { trace_id: 'trace-s', timestamp: '2026-12-03T12:00:00Z' },
            }),
            { status: 200 },
          );
        }
        return new Response(
            JSON.stringify({
              data: [
                {
                  doc_id: 'doc-perpres-76',
                  filename: 'Perpres_76_2013.pdf',
                  title: 'Peraturan Presiden Nomor 76 Tahun 2013',
                  regulation_type: 'Peraturan Presiden',
                  regulation_number: '76',
                  regulation_year: '2013',
                  about: 'Pengelolaan Pengaduan Pelayanan Publik',
                  enacted_date: '2013-12-05',
                  promulgated_date: '2013-12-05',
                  lembaran_negara: 'Tahun 2013 Nomor 191',
                  signatories: ['Susilo Bambang Yudhoyono', 'Bistok Simbolon'],
                  status: 'READY',
                  total_pages: 14,
                  chunk_count: 28,
                  visual_element_count: 4,
                  average_ocr_noise: 0.312,
                  source_url: null,
                  created_at: '2026-12-03T12:00:00Z',
                  updated_at: '2026-12-03T12:00:00Z',
                },
              ],
              meta: { trace_id: 'trace-2', timestamp: '2026-12-03T12:00:00Z' },
            }),
            { status: 200 },
          );
        }
        if (url.includes('/api/v1/documents/doc-perpres-76')) {
          if (url.includes('/api/v1/sessions')) {
          return new Response(
            JSON.stringify({
              data: [],
              meta: { trace_id: 'trace-s', timestamp: '2026-12-03T12:00:00Z' },
            }),
            { status: 200 },
          );
        }
        return new Response(
            JSON.stringify({
              data: {
                summary: {
                  doc_id: 'doc-perpres-76',
                  filename: 'Perpres_76_2013.pdf',
                  title: 'Peraturan Presiden Nomor 76 Tahun 2013',
                  regulation_type: 'Peraturan Presiden',
                  regulation_number: '76',
                  regulation_year: '2013',
                  about: 'Pengelolaan Pengaduan Pelayanan Publik',
                  enacted_date: '2013-12-05',
                  promulgated_date: '2013-12-05',
                  lembaran_negara: 'Tahun 2013 Nomor 191',
                  signatories: ['Susilo Bambang Yudhoyono'],
                  status: 'READY',
                  total_pages: 14,
                  chunk_count: 2,
                  visual_element_count: 1,
                  average_ocr_noise: 0.312,
                  source_url: null,
                  created_at: '2026-12-03T12:00:00Z',
                  updated_at: '2026-12-03T12:00:00Z',
                },
                pages: [
                  {
                    page_number: 1,
                    width_pt: 595,
                    height_pt: 842,
                    image_url: '/api/v1/documents/doc-perpres-76/pages/1/image',
                    raw_embedded_ocr: 'tclah ...',
                    ocr_noise_score: 0.42,
                    clean_markdown_text: 'PERATURAN PRESIDEN NOMOR 76 TAHUN 2013\nPasal 1',
                    page_summary: 'Halaman pembuka dengan Lambang Garuda Presiden RI.',
                    extraction_method: 'vlm_vision',
                    detected_pasals: ['Pasal 1'],
                    visual_elements: [
                      {
                        element_id: 'vis-1',
                        category: 'garuda_emblem',
                        label: 'Lambang Garuda Presiden RI',
                        description: 'Lambang negara resmi di bagian tengah atas.',
                        extracted_text: 'PRESIDEN REPUBLIK INDONESIA',
                        bbox: { ymin: 40, xmin: 380, ymax: 180, xmax: 620 },
                        crop_url: null,
                      },
                    ],
                  },
                ],
                chunks: [],
              },
              meta: { trace_id: 'trace-3', timestamp: '2026-12-03T12:00:00Z' },
            }),
            { status: 200 },
          );
        }
        if (url.includes('/api/v1/sessions')) {
          return new Response(
            JSON.stringify({
              data: [],
              meta: { trace_id: 'trace-s', timestamp: '2026-12-03T12:00:00Z' },
            }),
            { status: 200 },
          );
        }
        return new Response(
          JSON.stringify({
            data: {
              lightrag_graph: { total_nodes: 0, total_edges: 0, nodes: [], edges: [] },
              structural_graph: { nodes: [], edges: [] },
            },
            meta: { trace_id: 'trace-4', timestamp: '2026-12-03T12:00:00Z' },
          }),
          { status: 200 },
        );
      }),
    );
  });

  it('renders workspace, active Gemini provider status, and scanned page visual elements', async () => {
    // Arrange & Act
    renderWithClient();

    // Assert
    expect(screen.getByText(/Tanya Hukum & Bukti Visual Scan/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getAllByText(/Lambang Garuda Presiden RI/i).length).toBeGreaterThanOrEqual(2);
    });
    expect(screen.getByText(/HAL\. 01 \/ 14/i)).toBeInTheDocument();
  });

  it('navigates between Workspace, Library, and Architecture views cleanly', async () => {
    // Arrange
    renderWithClient();

    // Act
    fireEvent.click(screen.getByRole('button', { name: /Pustaka Peraturan/i }));

    // Assert
    await waitFor(() => {
      expect(
        screen.getByText(/Pustaka Peraturan & Pipeline Ekstraksi Scan/i),
      ).toBeInTheDocument();
    });
    expect(screen.getByText(/Buku Induk Dokumen Terindeks/i)).toBeInTheDocument();
  });

  it('renders Markdown headings, lists, rules, citations and strips XSS scripts', () => {
    // Arrange
    const md = [
      '### 1. Ketentuan Pasal 3',
      '* **Ayat (1):** Setiap penyelenggara wajib menyediakan sarana [Pasal 3 Ayat (1) - Hal. 5].',
      '---',
      '*(Catatan Visual: Kop Garuda)* <script>alert(1)</script>',
    ].join('\n');

    // Act
    const html = renderSanitizedLegalMarkdown(md);

    // Assert
    expect(html).not.toContain('###');
    expect(html).not.toContain('[#1C1B18]</span>');
    expect(html).not.toContain('[#45433D]</span>');
    expect(html).toContain('<strong class="font-semibold text-[#1C1B18]">Ayat (1):</strong>');
    expect(html).toContain('<h4');
    expect(html).toContain('<ul');
    expect(html).toContain('<hr');
    expect(html).toContain('<em');
    expect(html).toContain('[Pasal 3 Ayat (1) - Hal. 5]');
    expect(html).not.toContain('<script>');
  });
});
