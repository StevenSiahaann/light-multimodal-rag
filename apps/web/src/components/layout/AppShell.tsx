import type { ReactNode } from 'react';
import {
  BookOpenCheck,
  FileScan,
  MessageSquare,
  MessageSquarePlus,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  Scale,
  Trash2,
} from 'lucide-react';
import { useChatSessions, useDeleteSessionMutation } from '@/state/useLexQueries';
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
  const {
    activeRoute,
    setRoute,
    sidebarCollapsed,
    toggleSidebar,
    activeSessionId,
    setActiveSessionId,
    startNewSession,
  } = useWorkbenchStore();
  const { data: sessionsEnv } = useChatSessions();
  const deleteSessionMut = useDeleteSessionMutation();
  const sessions = sessionsEnv?.data ?? [];

  async function handleDeleteSession(sessionId: string) {
    await deleteSessionMut.mutateAsync(sessionId);
    if (activeSessionId === sessionId) {
      startNewSession();
    }
  }

  return (
    <div className="flex min-h-dvh bg-[var(--surface-canvas)] text-[var(--ink-primary)]">
      {/* Solid Opaque Scholarly Left Rail */}
      <aside
        className={`hidden shrink-0 flex-col border-r border-[#2B3331] bg-[var(--surface-rail)] text-[var(--ink-on-dark)] transition-all duration-150 lg:flex ${
          sidebarCollapsed ? 'w-20' : 'w-68'
        }`}
      >
        {/* Brand Header */}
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

        {/* Primary Navigation */}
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

        {/* Persistent Chat Sessions History inside Left Rail */}
        {!sidebarCollapsed ? (
          <div className="mt-5 flex min-h-0 flex-1 flex-col border-t border-[#2B3331] px-3 pt-4 pb-4">
            <div className="flex items-center justify-between px-1">
              <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#8B9491]">
                Riwayat Sesi
              </span>
              <button
                type="button"
                onClick={() => {
                  startNewSession();
                  setRoute('workspace');
                }}
                className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-semibold text-[#D6F3EE] hover:bg-[var(--surface-rail-hover)] hover:text-white"
              >
                <MessageSquarePlus className="h-3.5 w-3.5" />
                Baru
              </button>
            </div>

            <div className="mt-2 flex-1 space-y-1 overflow-y-auto pr-0.5">
              {sessions.length === 0 ? (
                <p className="px-2 py-2 text-xs text-[#8B9491]">
                  Belum ada sesi tersimpan. Ajukan pertanyaan untuk menyimpan riwayat otomatis.
                </p>
              ) : (
                sessions.map((sess) => {
                  const isSelected = activeSessionId === sess.session_id;
                  return (
                    <div
                      key={sess.session_id}
                      className={`group flex items-center gap-1.5 rounded-lg px-2 py-2 text-xs transition-colors ${
                        isSelected
                          ? 'bg-[var(--surface-rail-hover)] text-white'
                          : 'text-[var(--ink-on-dark-muted)] hover:bg-[var(--surface-rail-hover)] hover:text-white'
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => {
                          setActiveSessionId(sess.session_id);
                          setRoute('workspace');
                        }}
                        className="flex min-w-0 flex-1 items-center gap-2 text-left"
                      >
                        <MessageSquare className="h-3.5 w-3.5 shrink-0 text-[#38C9BA]" />
                        <div className="min-w-0 flex-1">
                          <div className="truncate font-medium">{sess.title}</div>
                          <div className="font-mono text-[10px] text-[#8B9491]">
                            {sess.turn_count} tanya
                          </div>
                        </div>
                      </button>
                      <button
                        type="button"
                        aria-label={`Hapus sesi ${sess.title}`}
                        disabled={deleteSessionMut.isPending}
                        onClick={() => void handleDeleteSession(sess.session_id)}
                        className="rounded p-1 text-[#8B9491] opacity-0 transition-opacity hover:bg-[#3B1513] hover:text-[#FECACA] group-hover:opacity-100 focus:opacity-100"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        ) : (
          <div className="mt-4 flex justify-center border-t border-[#2B3331] pt-4">
            <button
              type="button"
              title="Sesi Percakapan Baru"
              aria-label="Sesi Percakapan Baru"
              onClick={() => {
                startNewSession();
                setRoute('workspace');
              }}
              className="rounded-lg p-2.5 text-[var(--ink-on-dark-muted)] hover:bg-[var(--surface-rail-hover)] hover:text-white"
            >
              <MessageSquarePlus className="h-5 w-5" />
            </button>
          </div>
        )}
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
