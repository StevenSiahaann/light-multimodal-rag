import { useEffect, useState, type FormEvent } from 'react';
import { ArrowUpRight, Eye, Loader2, MessageSquarePlus, Send, Sparkles, Trash2 } from 'lucide-react';
import { ScannedPageInspector } from '@/features/viewer/ScannedPageInspector';
import { renderSanitizedLegalMarkdown } from '@/lib/markdown';
import {
  useChatSessionDetail,
  useChatSessions,
  useDeleteSessionMutation,
  useDocuments,
  useRagQueryMutation,
} from '@/state/useLexQueries';
import { useWorkbenchStore } from '@/state/useWorkbenchStore';
import type { RetrievalMode } from '@/types/api';

const STARTER_PROMPTS = [
  {
    tag: 'PASAL & KEWAJIBAN',
    text: 'Apa kewajiban setiap penyelenggara pelayanan publik dalam menyediakan sarana pengaduan menurut Pasal 3 dan Pasal 5 Perpres 76 Tahun 2013?',
  },
  {
    tag: 'VISUAL & PENGESAHAN SCAN',
    text: 'Periksa elemen visual pada Halaman 1 dan Halaman 13–14: lambang negara apa yang tercetak di kepala dokumen, siapa pejabat yang menetapkan dan mengesahkan salinan, serta stempel instansi apa yang tampak?',
  },
  {
    tag: 'HAK PENGADU & LARANGAN',
    text: 'Siapa saja yang berhak menyampaikan pengaduan dan apa saja larangan bagi pengelola pengaduan menurut Perpres Nomor 76 Tahun 2013?',
  },
];

export function RagWorkspaceView() {
  const [question, setQuestion] = useState('');
  const {
    retrievalMode,
    vlmEnhanced,
    activeSessionId,
    chatHistory,
    selectedDocId,
    setRetrievalMode,
    setVlmEnhanced,
    setActiveSessionId,
    hydrateChatHistory,
    startNewSession,
    appendChatTurn,
    focusCitation,
  } = useWorkbenchStore();

  const { data: docsEnv } = useDocuments();
  const { data: sessionsEnv } = useChatSessions();
  const { data: sessionDetailEnv } = useChatSessionDetail(activeSessionId);
  const deleteSessionMut = useDeleteSessionMutation();
  const docs = docsEnv?.data ?? [];
  const sessions = sessionsEnv?.data ?? [];
  const queryMutation = useRagQueryMutation();

  useEffect(() => {
    const turns = sessionDetailEnv?.data.turns;
    if (turns && turns.length > 0) {
      hydrateChatHistory(
        turns.map((t) => ({
          id: t.id,
          question: t.question,
          result: t.result,
          traceId: '',
          askedAt: new Date(t.asked_at).toLocaleTimeString('id-ID', {
            hour: '2-digit',
            minute: '2-digit',
          }),
        })),
      );
    }
  }, [sessionDetailEnv?.data.session_id, sessionDetailEnv?.data.turns, hydrateChatHistory]);

  async function submitQuestion(textToAsk: string) {
    const trimmed = textToAsk.trim();
    if (!trimmed || queryMutation.isPending) return;
    const envelope = await queryMutation.mutateAsync({
      query: trimmed,
      mode: retrievalMode,
      vlmEnhanced,
      docId: selectedDocId,
      sessionId: activeSessionId,
    });
    if (envelope.data.session_id && envelope.data.session_id !== activeSessionId) {
      setActiveSessionId(envelope.data.session_id);
    }
    appendChatTurn({
      id: `${Date.now()}`,
      question: trimmed,
      result: envelope.data,
      traceId: envelope.meta.trace_id,
      askedAt: new Date().toLocaleTimeString('id-ID', {
        hour: '2-digit',
        minute: '2-digit',
      }),
    });
    const topCitation = envelope.data.citations[0];
    if (topCitation) {
      focusCitation(topCitation);
    }
    setQuestion('');
  }

  async function handleDeleteCurrentSession() {
    if (!activeSessionId) {
      startNewSession();
      return;
    }
    await deleteSessionMut.mutateAsync(activeSessionId);
    startNewSession();
  }

  function handleFormSubmit(e: FormEvent) {
    e.preventDefault();
    void submitQuestion(question);
  }

  return (
    <div className="grid min-h-dvh grid-cols-1 lg:h-dvh lg:grid-cols-12">
      {/* Left Pane: Multimodal Legal RAG Inquiry */}
      <section className="flex flex-col border-b border-[var(--border-subtle)] bg-[var(--surface-canvas)] lg:col-span-7 lg:h-dvh lg:border-r lg:border-b-0">
        {/* Editorial Studio Header */}
        <div className="border-b border-[var(--border-subtle)] bg-[var(--surface-sheet)] px-6 py-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <h1 className="font-[family-name:var(--font-editorial)] text-2xl text-[var(--ink-primary)] sm:text-3xl">
                Tanya Hukum &amp; Bukti Visual Scan
              </h1>
              <p className="mt-0.5 text-xs text-[var(--ink-secondary)]">
                Penelusuran hibrida Knowledge Graph + Vektor + VLM langsung pada citra halaman
                peraturan Indonesia.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <label className="flex items-center gap-1.5 text-xs text-[var(--ink-secondary)]">
                <span className="font-mono">MODE</span>
                <select
                  value={retrievalMode}
                  onChange={(e) => setRetrievalMode(e.target.value as RetrievalMode)}
                  className="rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-well)] px-2.5 py-1 font-mono text-xs font-semibold text-[var(--ink-primary)]"
                >
                  <option value="hybrid">hybrid (Graph+Vector+BM25)</option>
                  <option value="local">local (Entitas Spesifik)</option>
                  <option value="global">global (Relasi Lintas-Bab)</option>
                  <option value="naive">naive (Vektor Klausul)</option>
                </select>
              </label>

              <button
                type="button"
                role="switch"
                aria-checked={vlmEnhanced}
                onClick={() => setVlmEnhanced(!vlmEnhanced)}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-semibold transition-colors ${
                  vlmEnhanced
                    ? 'border-[#083B36] bg-[var(--accent-tint)] text-[var(--accent-tint-text)]'
                    : 'border-[var(--border-subtle)] bg-[var(--surface-well)] text-[var(--ink-secondary)]'
                }`}
              >
                <Eye className="h-3.5 w-3.5" />
                VLM Citra: {vlmEnhanced ? 'AKTIF' : 'MATI'}
              </button>
            </div>
          </div>

          {/* Persistent Chat Memory Bar */}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-subtle)] pt-2.5 text-xs">
            <div className="flex items-center gap-2">
              <span className="font-mono text-[11px] text-[var(--ink-secondary)]">MEMORI SESI</span>
              <select
                aria-label="Pilih sesi percakapan"
                value={activeSessionId ?? ''}
                onChange={(e) => {
                  const val = e.target.value;
                  if (!val) {
                    startNewSession();
                  } else {
                    setActiveSessionId(val);
                  }
                }}
                className="max-w-[240px] truncate rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-well)] px-2.5 py-1 text-xs font-medium text-[var(--ink-primary)]"
              >
                <option value="">Sesi Baru (Belum tersimpan)</option>
                {sessions.map((s) => (
                  <option key={s.session_id} value={s.session_id}>
                    {s.title} ({s.turn_count} tanya)
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={startNewSession}
                className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-sheet)] px-2.5 py-1 text-xs font-semibold text-[var(--ink-primary)] hover:bg-[var(--surface-well)]"
              >
                <MessageSquarePlus className="h-3.5 w-3.5 text-[var(--accent-text)]" />
                Sesi Baru
              </button>
              {activeSessionId && (
                <button
                  type="button"
                  onClick={() => void handleDeleteCurrentSession()}
                  disabled={deleteSessionMut.isPending}
                  title="Hapus sesi percakapan ini"
                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-sheet)] px-2 py-1 text-xs text-[var(--danger-text)] hover:bg-[var(--danger-tint)]"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>
        </div>

        {/* Conversation Thread */}
        <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
          {chatHistory.length === 0 ? (
            <div className="space-y-4">
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-sheet)] p-5">
                <div className="font-mono text-xs font-semibold uppercase tracking-wider text-[var(--accent-text)]">
                  Siap Menguji Dokumen Hukum Hasil Scan ({docs.length} dokumen terindeks)
                </div>
                <p className="mt-1.5 text-sm leading-relaxed text-[var(--ink-secondary)]">
                  Pilih salah satu contoh pertanyaan di bawah untuk menguji pemahaman{' '}
                  <strong>Pasal/Ayat</strong> maupun <strong>atribut visual halaman scan</strong>{' '}
                  (Lambang Garuda, kop resmi, tanda tangan pejabat, dan cap basah pengesahan). Klik
                  kutipan pada jawaban untuk membuka halaman scan asli di panel kanan.
                </p>
              </div>

              <div className="grid gap-3">
                {STARTER_PROMPTS.map((item) => (
                  <button
                    key={item.tag}
                    type="button"
                    onClick={() => void submitQuestion(item.text)}
                    disabled={queryMutation.isPending}
                    className="group rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-sheet)] p-4 text-left transition-colors hover:border-[var(--border-strong)] disabled:opacity-50"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-[11px] font-semibold text-[var(--accent-text)]">
                        {item.tag}
                      </span>
                      <ArrowUpRight className="h-4 w-4 text-[var(--ink-secondary)] transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
                    </div>
                    <p className="mt-1.5 text-sm font-medium text-[var(--ink-primary)]">
                      {item.text}
                    </p>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            chatHistory.map((turn) => (
              <article key={turn.id} className="space-y-3">
                {/* User Question */}
                <div className="ml-auto max-w-2xl rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-well)] px-4 py-3">
                  <div className="flex items-center justify-between text-[11px] text-[var(--ink-secondary)]">
                    <span className="font-semibold">Pertanyaan Analis</span>
                    <span className="font-mono">{turn.askedAt}</span>
                  </div>
                  <p className="mt-1 text-sm font-medium text-[var(--ink-primary)]">
                    {turn.question}
                  </p>
                </div>

                {/* Grounded Answer Sheet */}
                <div className="rounded-xl border border-[var(--border-strong)] bg-[var(--surface-sheet)] p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b-4 border-double border-[var(--border-subtle)] pb-2.5">
                    <div className="flex items-center gap-2">
                      <Sparkles className="h-4 w-4 text-[var(--accent-text)]" />
                      <span className="font-semibold text-xs text-[var(--ink-primary)]">
                        Analisis Hukum Terverifikasi
                      </span>
                      {turn.result.vlm_enhanced_used && (
                        <span className="rounded bg-[var(--accent-tint)] px-2 py-0.5 font-mono text-[11px] font-semibold text-[var(--accent-tint-text)]">
                          VLM Hal. {turn.result.inspected_pages.join(', ')}
                        </span>
                      )}
                    </div>
                    <span className="tabular-nums font-mono text-[11px] text-[var(--ink-secondary)]">
                      {turn.result.mode} · {turn.result.latency_ms} ms
                    </span>
                  </div>

                  <div
                    className="mt-3.5 text-sm leading-relaxed text-[var(--ink-primary)]"
                    dangerouslySetInnerHTML={{
                      __html: renderSanitizedLegalMarkdown(turn.result.answer),
                    }}
                  />

                  {/* Clickable Multimodal Citations */}
                  {turn.result.citations.length > 0 && (
                    <div className="mt-4 border-t border-[var(--border-subtle)] pt-3">
                      <div className="mb-2 font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
                        Kutipan Pasal &amp; Bukti Halaman Scan (Klik untuk Inspeksi)
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {turn.result.citations.map((cit) => (
                          <button
                            key={cit.chunk_id}
                            type="button"
                            onClick={() => focusCitation(cit)}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-well)] px-2.5 py-1.5 text-left text-xs font-medium text-[var(--ink-primary)] hover:border-[var(--accent-bg)] hover:bg-[var(--accent-tint)]"
                          >
                            <span className="tabular-nums font-mono text-[11px] font-semibold text-[var(--accent-text)]">
                              Hal.{cit.page_number}
                            </span>
                            <span className="max-w-[240px] truncate">{cit.citation_label}</span>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </article>
            ))
          )}

          {queryMutation.isError && (
            <div
              role="alert"
              className="rounded-xl border border-[#F0B4AE] bg-[var(--danger-tint)] p-4 text-xs text-[var(--danger-text)]"
            >
              <strong>Gagal memproses pertanyaan:</strong> {queryMutation.error.message}
            </div>
          )}
        </div>

        {/* Composer Form */}
        <form
          onSubmit={handleFormSubmit}
          className="border-t border-[var(--border-subtle)] bg-[var(--surface-sheet)] p-4"
        >
          <div className="flex gap-2.5">
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Tanyakan isi Pasal, Ayat, tabel, tanda tangan, atau cap pada PDF scan..."
              className="min-w-0 flex-1 rounded-lg border border-[var(--border-strong)] bg-[var(--surface-canvas)] px-3.5 py-2.5 text-sm text-[var(--ink-primary)] placeholder:text-[var(--ink-secondary)]"
            />
            <button
              type="submit"
              disabled={queryMutation.isPending || question.trim().length < 3}
              className="tactile-btn-primary inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold disabled:opacity-50"
            >
              {queryMutation.isPending ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Menganalisis...
                </>
              ) : (
                <>
                  <Send className="h-4 w-4" />
                  Tanya
                </>
              )}
            </button>
          </div>
        </form>
      </section>

      {/* Right Pane: Side-by-Side Scanned PDF Page Inspector */}
      <aside className="lg:col-span-5 lg:h-dvh lg:overflow-hidden">
        <ScannedPageInspector />
      </aside>
    </div>
  );
}

