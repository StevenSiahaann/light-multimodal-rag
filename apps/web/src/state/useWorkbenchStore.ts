import { create } from 'zustand';
import type { BoundingBox, CitationDto, QueryResultDto, RetrievalMode } from '@/types/api';

export type WorkbenchRoute = 'workspace' | 'library' | 'architecture';
export type InspectorTab = 'scan' | 'ocr_diff' | 'clauses';

export interface ChatTurn {
  id: string;
  question: string;
  result: QueryResultDto;
  traceId: string;
  askedAt: string;
}

interface WorkbenchState {
  activeRoute: WorkbenchRoute;
  sidebarCollapsed: boolean;
  selectedDocId: string | null;
  selectedPageNumber: number;
  highlightedBbox: BoundingBox | null;
  highlightedLabel: string | null;
  inspectorTab: InspectorTab;
  retrievalMode: RetrievalMode;
  vlmEnhanced: boolean;
  chatHistory: ChatTurn[];

  setRoute: (route: WorkbenchRoute) => void;
  toggleSidebar: () => void;
  selectDocumentPage: (
    docId: string,
    pageNumber?: number,
    bbox?: BoundingBox | null,
    label?: string | null,
  ) => void;
  focusCitation: (citation: CitationDto) => void;
  setInspectorTab: (tab: InspectorTab) => void;
  setRetrievalMode: (mode: RetrievalMode) => void;
  setVlmEnhanced: (enabled: boolean) => void;
  appendChatTurn: (turn: ChatTurn) => void;
  clearHighlight: () => void;
}

export const useWorkbenchStore = create<WorkbenchState>((set) => ({
  activeRoute: 'workspace',
  sidebarCollapsed: false,
  selectedDocId: null,
  selectedPageNumber: 1,
  highlightedBbox: null,
  highlightedLabel: null,
  inspectorTab: 'scan',
  retrievalMode: 'hybrid',
  vlmEnhanced: true,
  chatHistory: [],

  setRoute: (route) => set({ activeRoute: route }),
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
  selectDocumentPage: (docId, pageNumber = 1, bbox = null, label = null) =>
    set({
      selectedDocId: docId,
      selectedPageNumber: pageNumber,
      highlightedBbox: bbox,
      highlightedLabel: label,
    }),
  focusCitation: (citation) => {
    const firstVisual = citation.visual_elements[0];
    set({
      selectedDocId: citation.doc_id,
      selectedPageNumber: citation.page_number,
      highlightedBbox: firstVisual?.bbox ?? null,
      highlightedLabel: firstVisual?.label ?? citation.citation_label,
      inspectorTab: 'scan',
    });
  },
  setInspectorTab: (tab) => set({ inspectorTab: tab }),
  setRetrievalMode: (mode) => set({ retrievalMode: mode }),
  setVlmEnhanced: (enabled) => set({ vlmEnhanced: enabled }),
  appendChatTurn: (turn) =>
    set((s) => ({ chatHistory: [...s.chatHistory, turn] })),
  clearHighlight: () => set({ highlightedBbox: null, highlightedLabel: null }),
}));

