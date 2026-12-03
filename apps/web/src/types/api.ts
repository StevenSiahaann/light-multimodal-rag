export type RetrievalMode = 'hybrid' | 'local' | 'global' | 'naive';

export interface BoundingBox {
  ymin: number;
  xmin: number;
  ymax: number;
  xmax: number;
}

export interface VisualElementDto {
  element_id: string;
  page_number?: number;
  category:
    | 'garuda_emblem'
    | 'letterhead'
    | 'table'
    | 'diagram_flowchart'
    | 'signature_block'
    | 'official_stamp'
    | 'salinan_seal'
    | 'marginal_layout';
  label: string;
  description: string;
  extracted_text: string;
  bbox: BoundingBox | null;
  crop_url: string | null;
  confidence?: number;
}

export interface DocumentSummary {
  doc_id: string;
  filename: string;
  title: string;
  regulation_type: string;
  regulation_number: string;
  regulation_year: string;
  about: string;
  enacted_date: string;
  promulgated_date: string;
  lembaran_negara: string;
  signatories: string[];
  status: string;
  total_pages: number;
  chunk_count: number;
  visual_element_count: number;
  average_ocr_noise: number;
  source_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface ExtractedPageDto {
  page_number: number;
  width_pt: number;
  height_pt: number;
  image_url: string;
  raw_embedded_ocr: string;
  ocr_noise_score: number;
  clean_markdown_text: string;
  page_summary: string;
  extraction_method: 'vlm_vision' | 'embedded_ocr_fallback';
  detected_pasals: string[];
  visual_elements: VisualElementDto[];
}

export interface LegalChunkDto {
  chunk_id: string;
  doc_id: string;
  page_number: number;
  clause_type: string;
  citation_label: string;
  text: string;
  bab: string | null;
  bagian: string | null;
  pasal: string | null;
  ayat: string | null;
  visual_element_ids: string[];
}

export interface DocumentDetail {
  summary: DocumentSummary;
  pages: ExtractedPageDto[];
  chunks: LegalChunkDto[];
}

export interface CitationDto {
  chunk_id: string;
  doc_id: string;
  doc_title: string;
  page_number: number;
  clause_type: string;
  citation_label: string;
  pasal: string | null;
  snippet: string;
  score: number;
  page_image_url: string;
  visual_elements: VisualElementDto[];
  source_channel: string;
}

export interface QueryResultDto {
  session_id?: string;
  answer: string;
  mode: RetrievalMode;
  vlm_enhanced_used: boolean;
  inspected_pages: number[];
  citations: CitationDto[];
  graph_context_excerpt: string;
  latency_ms: number;
}

export interface ChatSessionSummaryDto {
  session_id: string;
  title: string;
  turn_count: number;
  updated_at: string;
}

export interface PersistedTurnDto {
  id: string;
  question: string;
  asked_at: string;
  result: QueryResultDto;
}

export interface ChatSessionDetailDto {
  session_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  turns: PersistedTurnDto[];
}

export interface SystemConfigDto {
  active_provider: string;
  provider_configured: boolean;
  llm_model: string;
  vision_model: string;
  embedding_model: string;
  embedding_dim: number;
  supported_providers: { id: string; label: string; env_switch: string }[];
  parser_mode: string;
  render_dpi: number;
  sample_pdf_available: boolean;
  sample_pdf_name: string;
  allowed_download_hosts: string[];
}

export interface GraphNodeDto {
  id: string;
  entity_type: string;
  description: string;
  degree: number;
}

export interface GraphEdgeDto {
  source: string;
  target: string;
  keywords: string;
  description: string;
}

export interface GraphPayloadDto {
  lightrag_graph: {
    total_nodes: number;
    total_edges: number;
    nodes: GraphNodeDto[];
    edges: GraphEdgeDto[];
  };
  structural_graph: {
    nodes: GraphNodeDto[];
    edges: GraphEdgeDto[];
  };
}

export interface IngestJobDto {
  job_id: string;
  filename: string;
  stage: 'QUEUED' | 'EXTRACTING' | 'INDEXING' | 'READY' | 'FAILED';
  completed_pages: number;
  total_pages: number;
  doc_id: string | null;
  error: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApiEnvelope<T> {
  data: T;
  meta: {
    trace_id: string;
    timestamp: string;
    provider?: string | null;
    model?: string | null;
  };
}

