import { Cpu, Database, Layers, Network, ShieldCheck } from 'lucide-react';
import { useKnowledgeGraph, useSystemConfig } from '@/state/useLexQueries';

const PRODUCTION_TIERS = [
  {
    step: '01',
    title: 'Edge, WAF & API Gateway',
    icon: ShieldCheck,
    detail:
      'Cloud CDN + WAF, terminasi TLS 1.3, JWT RBAC, pembatasan kuota token per tenant (OWASP LLM04), pelacakan W3C X-Trace-Id, dan Idempotency-Key.',
  },
  {
    step: '02',
    title: 'Event-Driven GPU/CPU Ingestion Fleet (KEDA)',
    icon: Cpu,
    detail:
      'Unggahan ribuan PDF JDIH masuk ke Object Storage (GCS/S3) + Kafka/PubSub Outbox. Worker CPU merasterisasi halaman secara paralel, sedangkan GPU Pool (vLLM Qwen2.5-VL / Gemini) mengekstrak teks & bukti visual dengan Dead-Letter Queue.',
  },
  {
    step: '03',
    title: 'Hybrid Multimodal Storage (Vector + BM25 + Graph)',
    icon: Database,
    detail:
      'PostgreSQL 16 + pgvector / Qdrant untuk dense-sparse hybrid search (eksak Pasal/Ayat + semantik), Neo4j untuk relasi lintas-peraturan LightRAG, dan Redis 7 Semantic Cache ber-TTL jitter.',
  },
  {
    step: '04',
    title: 'Stateless Query & Inference Router',
    icon: Layers,
    detail:
      'LiteLLM Gateway dengan Circuit Breaker (Full Jitter) merutekan beban secara mulus antara Gemini API dan klaster vLLM lokal beserta pemantauan OpenTelemetry + evaluasi RAGAS berkelanjutan.',
  },
];

export function ArchitectureGraphView() {
  const { data: graphEnv, isLoading } = useKnowledgeGraph();
  const { data: sysEnv } = useSystemConfig();
  const sys = sysEnv?.data;
  const kg = graphEnv?.data.lightrag_graph;
  const struct = graphEnv?.data.structural_graph;

  const displayNodes =
    kg && kg.nodes.length > 0 ? kg.nodes : (struct?.nodes ?? []);
  const displayEdges =
    kg && kg.edges.length > 0 ? kg.edges : (struct?.edges ?? []);

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-6 py-6">
      <div className="border-b border-[var(--border-subtle)] pb-4">
        <h1 className="font-[family-name:var(--font-editorial)] text-3xl text-[var(--ink-primary)]">
          Knowledge Graph Hukum &amp; Arsitektur Skala Produksi
        </h1>
        <p className="mt-1 text-sm text-[var(--ink-secondary)]">
          Eksplorasi entitas peraturan terindeks serta rancangan topologi produksi (Deliverable B)
          dengan dukungan pergantian mulus antara Gemini API dan Local LLM.
        </p>
      </div>

      {/* Active Provider Switcher Overview */}
      <div className="rounded-xl border border-[var(--border-strong)] bg-[var(--surface-sheet)] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="font-mono text-xs font-semibold uppercase tracking-wider text-[var(--accent-text)]">
              Konfigurasi Model Multimodal Aktif
            </div>
            <div className="mt-1 font-mono text-sm font-semibold">
              Provider: {sys?.active_provider ?? 'gemini'} · LLM: {sys?.llm_model ?? '-'} · Vision:{' '}
              {sys?.vision_model ?? '-'} · Embed: {sys?.embedding_model ?? '-'} (
              {sys?.embedding_dim ?? 768}d)
            </div>
          </div>
        </div>
        <div className="mt-4 grid gap-3 md:grid-cols-3">
          {(sys?.supported_providers ?? []).map((p) => {
            const active = p.id === sys?.active_provider;
            return (
              <div
                key={p.id}
                className={`rounded-lg border p-3 text-xs ${
                  active
                    ? 'border-[var(--accent-bg)] bg-[var(--accent-tint)] text-[var(--accent-tint-text)]'
                    : 'border-[var(--border-subtle)] bg-[var(--surface-well)] text-[var(--ink-secondary)]'
                }`}
              >
                <div className="font-semibold">{p.label}</div>
                <div className="mt-1 font-mono text-[11px]">{p.env_switch}</div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Production Scaling Architecture Summary Cards */}
      <div className="grid gap-4 md:grid-cols-2">
        {PRODUCTION_TIERS.map((tier) => {
          const Icon = tier.icon;
          return (
            <div
              key={tier.step}
              className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-sheet)] p-5"
            >
              <div className="flex items-center gap-2.5">
                <span className="rounded bg-[var(--surface-well)] px-2 py-0.5 font-mono text-xs font-semibold text-[var(--accent-text)]">
                  LAYER {tier.step}
                </span>
                <Icon className="h-4 w-4 text-[var(--accent-text)]" />
                <h2 className="font-semibold text-sm text-[var(--ink-primary)]">{tier.title}</h2>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-[var(--ink-secondary)]">
                {tier.detail}
              </p>
            </div>
          );
        })}
      </div>

      {/* Live Multimodal Knowledge Graph Explorer */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-sheet)] p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-3">
          <div className="flex items-center gap-2">
            <Network className="h-4 w-4 text-[var(--accent-text)]" />
            <h2 className="font-semibold text-sm">
              Entitas &amp; Relasi Graf Hukum Terindeks
            </h2>
          </div>
          <span className="tabular-nums font-mono text-xs text-[var(--ink-secondary)]">
            Simpul LightRAG: {kg?.total_nodes ?? 0} · Relasi: {kg?.total_edges ?? 0}
          </span>
        </div>

        {isLoading ? (
          <p className="mt-4 text-xs text-[var(--ink-secondary)]">Memuat graf entitas...</p>
        ) : displayNodes.length === 0 ? (
          <p className="mt-4 text-xs text-[var(--ink-secondary)]">
            Graf masih kosong. Ingest dokumen pada menu <strong>Pustaka Peraturan</strong> untuk
            memetakan relasi Pasal, Pejabat, dan Bukti Visual.
          </p>
        ) : (
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <div className="space-y-2">
              <div className="font-mono text-[11px] font-semibold uppercase text-[var(--ink-secondary)]">
                Simpul Entitas Utama ({displayNodes.length})
              </div>
              <div className="max-h-80 space-y-2 overflow-y-auto pr-1">
                {displayNodes.slice(0, 20).map((node) => (
                  <div
                    key={node.id}
                    className="rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-well)] p-2.5 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--ink-primary)]">{node.id}</span>
                      <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-[var(--accent-text)]">
                        {node.entity_type}
                      </span>
                    </div>
                    {node.description && (
                      <p className="mt-1 text-[11px] text-[var(--ink-secondary)]">
                        {node.description}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div className="space-y-2">
              <div className="font-mono text-[11px] font-semibold uppercase text-[var(--ink-secondary)]">
                Hubungan Semantik &amp; Bukti Visual ({displayEdges.length})
              </div>
              <div className="max-h-80 space-y-2 overflow-y-auto pr-1">
                {displayEdges.slice(0, 20).map((edge, idx) => (
                  <div
                    key={`${edge.source}-${edge.target}-${idx}`}
                    className="rounded-lg border border-[var(--border-subtle)] bg-[var(--surface-canvas)] p-2.5 text-xs"
                  >
                    <div className="font-medium text-[var(--ink-primary)]">
                      {edge.source} <span className="font-mono text-[var(--accent-text)]">→</span>{' '}
                      {edge.target}
                    </div>
                    <div className="mt-1 font-mono text-[10px] text-[var(--accent-text)]">
                      {edge.keywords}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

