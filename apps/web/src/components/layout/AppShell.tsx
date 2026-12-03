import type { ReactNode } from 'react';
import {
  BookOpenCheck,
  FileScan,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  Scale,
} from 'lucide-react';
import { useSystemConfig } from '@/state/useLexQueries';
import { useWorkbenchStore, type WorkbenchRoute } from '@/state/useWorkbenchStore';

const NAV_ITEMS: {
  id: WorkbenchRoute;
  label: string;
  subtitle: string;
  icon: typeof BookOpenCheck;
}[] = [
  {
    id: 'workspace',
    label: 'Tanya Hukum & Scan',
    subtitle: 'RAG Multimodal & Bukti Halaman',
    icon: BookOpenCheck,
  },
  {
    id: 'library',
    label: 'Pustaka Peraturan',
    subtitle: 'Ingest PDF Scan & JDIH BPK',
    icon: FileScan,
  },
  {
    id: 'architecture',
    label: 'Grafik & Arsitektur',
    subtitle: 'Knowledge Graph & Skala Produksi',
    icon: Network,
  },
];

export function AppShell({ children }: { children: ReactNode }) {
  const { activeRoute, setRoute, sidebarCollapsed, toggleSidebar } = useWorkbenchStore();
  const { data: sysEnvelope } = useSystemConfig();
  const sys = sysEnvelope?.data;

  return (
    <div className="flex min-h-dvh bg-[var(--surface-canvas)] text-[var(--ink-primary)]">
      {/* Solid Opaque Scholarly Left Rail */}
      <aside
        className={`hidden shrink-0 flex-col justify-between border-r border-[#2B3331] bg-[var(--surface-rail)] text-[var(--ink-on-dark)] transition-all duration-150 lg:flex ${
          sidebarCollapsed ? 'w-20' : 'w-68'
        }`}
      >
        <div>
          <div className="flex items-center justify-between border-b border-[#2B3331] px-4 py-4">
            <div className="flex items-center gap-3 overflow-hidden">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[var(--accent-bg)] text-white">
                <Scale className="h-5 w-5" />
              </div>
              {!sidebarCollapsed && (
                <div className="min-w-0">
                  <div className="truncate font-[family-name:var(--font-editorial)] text-xl tracking-tight text-white">
                    Meja Baca JDIH
                  </div>
                  <div className="truncate font-mono text-[11px] text-[var(--ink-on-dark-muted)]">
                    LIGHT MULTIMODAL RAG
                  </div>
                </div>
              )}
            </div>
            <button
              type="button"
              onClick={toggleSidebar}
              aria-label={sidebarCollapsed ? 'Buka panel navigasi' : 'Ringkas panel navigasi'}
              className="rounded-lg p-2 text-[var(--ink-on-dark-muted)] hover:bg-[var(--surface-rail-hover)] hover:text-white"
            >
              {sidebarCollapsed ? (
                <PanelLeftOpen className="h-4 w-4" />
              ) : (
                <PanelLeftClose className="h-4 w-4" />
              )}
            </button>
          </div>

          <nav aria-label="Navigasi Utama" className="mt-4 space-y-1.5 px-3">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = activeRoute === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setRoute(item.id)}
                  className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left transition-colors ${
                    isActive
                      ? 'bg-[var(--accent-bg)] text-white'
                      : 'text-[var(--ink-on-dark-muted)] hover:bg-[var(--surface-rail-hover)] hover:text-white'
                  }`}
                >
                  <Icon className="h-5 w-5 shrink-0" />
                  {!sidebarCollapsed && (
                    <div className="min-w-0">
                      <div className="truncate text-sm font-semibold">{item.label}</div>
                      <div
                        className={`truncate text-xs ${
                          isActive ? 'text-[#D6F3EE]' : 'text-[#8B9491]'
                        }`}
                      >
                        {item.subtitle}
                      </div>
                    </div>
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        {/* Quiet Provider Indicator Dot (zero bordered badge clutter per DESIGN.md) */}
        <div className="border-t border-[#2B3331] px-4 py-4">
          <div className="flex items-center gap-2.5">
            <span
              className={`h-2.5 w-2.5 shrink-0 rounded-full ${
                sys?.provider_configured ? 'bg-[#38C9BA]' : 'bg-[#F59E0B]'
              }`}
            />
            {!sidebarCollapsed && (
              <div className="min-w-0 text-xs">
                <div className="truncate font-mono font-medium text-white">
                  {sys ? `${sys.active_provider} · ${sys.vision_model}` : 'Memuat konfigurasi...'}
                </div>
                <div className="truncate text-[var(--ink-on-dark-muted)]">
                  {sys?.provider_configured
                    ? `Siap (${sys.embedding_dim}d VLM+Graph)`
                    : 'API key belum diatur di .env'}
                </div>
              </div>
            )}
          </div>
        </div>
      </aside>

      {/* Main Studio Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile Top Navigation */}
        <header className="flex items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--surface-sheet)] px-4 py-3 lg:hidden">
          <div className="flex items-center gap-2">
            <Scale className="h-5 w-5 text-[var(--accent-text)]" />
            <span className="font-[family-name:var(--font-editorial)] text-lg font-medium">
              Meja Baca JDIH
            </span>
          </div>
          <div className="flex gap-1">
            {NAV_ITEMS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setRoute(item.id)}
                className={`rounded-lg px-2.5 py-1.5 text-xs font-semibold ${
                  activeRoute === item.id
                    ? 'bg-[var(--accent-bg)] text-white'
                    : 'bg-[var(--surface-well)] text-[var(--ink-secondary)]'
                }`}
              >
                {item.label.split(' ')[0]}
              </button>
            ))}
          </div>
        </header>

        <main className="min-w-0 flex-1">{children}</main>
      </div>
    </div>
  );
}

