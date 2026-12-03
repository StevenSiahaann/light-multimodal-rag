import type {
  ApiEnvelope,
  ChatSessionDetailDto,
  ChatSessionSummaryDto,
  DocumentDetail,
  DocumentSummary,
  GraphPayloadDto,
  IngestJobDto,
  QueryResultDto,
  RetrievalMode,
  SystemConfigDto,
} from '@/types/api';

export class ApiRequestError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly traceId: string;

  constructor(message: string, status: number, code = 'API_ERROR', traceId = '') {
    super(message);
    this.name = 'ApiRequestError';
    this.status = status;
    this.code = code;
    this.traceId = traceId;
  }
}

function makeIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID();
  }
  return `idem-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

async function parseResponse<T>(resp: Response): Promise<ApiEnvelope<T>> {
  const traceHeader = resp.headers.get('X-Trace-Id') ?? '';
  if (!resp.ok) {
    let detail = `Permintaan gagal dengan status HTTP ${resp.status}`;
    let code = 'HTTP_ERROR';
    try {
      const problem = (await resp.json()) as Record<string, unknown>;
      if (typeof problem.detail === 'string') {
        detail = problem.detail;
      }
      if (typeof problem.code === 'string') {
        code = problem.code;
      }
    } catch {
      // Keep fallback message
    }
    throw new ApiRequestError(detail, resp.status, code, traceHeader);
  }
  return (await resp.json()) as ApiEnvelope<T>;
}

export const lexApiClient = {
  async getSystemConfig(): Promise<ApiEnvelope<SystemConfigDto>> {
    const resp = await fetch('/api/v1/system/config');
    return parseResponse<SystemConfigDto>(resp);
  },

  async listDocuments(): Promise<ApiEnvelope<DocumentSummary[]>> {
    const resp = await fetch('/api/v1/documents');
    return parseResponse<DocumentSummary[]>(resp);
  },

  async getDocumentDetail(docId: string): Promise<ApiEnvelope<DocumentDetail>> {
    const resp = await fetch(`/api/v1/documents/${encodeURIComponent(docId)}`);
    return parseResponse<DocumentDetail>(resp);
  },

  async ingestSampleAsync(options?: {
    forceReingest?: boolean;
    useVisionModel?: boolean;
  }): Promise<ApiEnvelope<IngestJobDto>> {
    const resp = await fetch('/api/v1/documents/ingest-sample', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Idempotency-Key': makeIdempotencyKey(),
      },
      body: JSON.stringify({
        force_reingest: options?.forceReingest ?? false,
        use_vision_model: options?.useVisionModel ?? true,
        async_mode: true,
      }),
    });
    return parseResponse<IngestJobDto>(resp);
  },

  async uploadPdfAsync(
    file: File,
    useVisionModel = true,
  ): Promise<ApiEnvelope<IngestJobDto>> {
    const formData = new FormData();
    formData.append('file', file);
    const resp = await fetch(
      `/api/v1/documents/upload?use_vision_model=${String(useVisionModel)}&async_mode=true`,
      {
        method: 'POST',
        headers: {
          'Idempotency-Key': makeIdempotencyKey(),
        },
        body: formData,
      },
    );
    return parseResponse<IngestJobDto>(resp);
  },

  async ingestUrlAsync(
    url: string,
    useVisionModel = true,
  ): Promise<ApiEnvelope<IngestJobDto>> {
    const resp = await fetch('/api/v1/documents/ingest-url', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Idempotency-Key': makeIdempotencyKey(),
      },
      body: JSON.stringify({
        url,
        use_vision_model: useVisionModel,
        async_mode: true,
      }),
    });
    return parseResponse<IngestJobDto>(resp);
  },

  async getIngestJob(jobId: string): Promise<ApiEnvelope<IngestJobDto>> {
    const resp = await fetch(`/api/v1/jobs/${encodeURIComponent(jobId)}`);
    return parseResponse<IngestJobDto>(resp);
  },

  async queryRag(params: {
    query: string;
    mode: RetrievalMode;
    vlmEnhanced: boolean;
    topK?: number;
    docId?: string | null;
    sessionId?: string | null;
  }): Promise<ApiEnvelope<QueryResultDto>> {
    const resp = await fetch('/api/v1/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        query: params.query,
        mode: params.mode,
        vlm_enhanced: params.vlmEnhanced,
        top_k: params.topK ?? 6,
        doc_id: params.docId ?? null,
        session_id: params.sessionId ?? null,
      }),
    });
    return parseResponse<QueryResultDto>(resp);
  },

  async listSessions(): Promise<ApiEnvelope<ChatSessionSummaryDto[]>> {
    const resp = await fetch('/api/v1/sessions');
    return parseResponse<ChatSessionSummaryDto[]>(resp);
  },

  async getSession(sessionId: string): Promise<ApiEnvelope<ChatSessionDetailDto>> {
    const resp = await fetch(`/api/v1/sessions/${encodeURIComponent(sessionId)}`);
    return parseResponse<ChatSessionDetailDto>(resp);
  },

  async deleteSession(sessionId: string): Promise<ApiEnvelope<{ deleted: boolean }>> {
    const resp = await fetch(`/api/v1/sessions/${encodeURIComponent(sessionId)}`, {
      method: 'DELETE',
    });
    return parseResponse<{ deleted: boolean }>(resp);
  },

  async getGraph(limit = 45): Promise<ApiEnvelope<GraphPayloadDto>> {
    const resp = await fetch(`/api/v1/graph?limit=${limit}`);
    return parseResponse<GraphPayloadDto>(resp);
  },
};

