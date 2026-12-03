import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { lexApiClient } from '@/lib/apiClient';
import type { RetrievalMode } from '@/types/api';

export function useSystemConfig() {
  return useQuery({
    queryKey: ['system-config'],
    queryFn: () => lexApiClient.getSystemConfig(),
    staleTime: 30_000,
  });
}

export function useDocuments() {
  return useQuery({
    queryKey: ['documents'],
    queryFn: () => lexApiClient.listDocuments(),
    staleTime: 10_000,
  });
}

export function useDocumentDetail(docId: string | null) {
  return useQuery({
    queryKey: ['document-detail', docId],
    queryFn: () => lexApiClient.getDocumentDetail(docId!),
    enabled: Boolean(docId),
    staleTime: 30_000,
  });
}

export function useKnowledgeGraph() {
  return useQuery({
    queryKey: ['knowledge-graph'],
    queryFn: () => lexApiClient.getGraph(50),
    staleTime: 20_000,
  });
}

export function useIngestJobStatus(jobId: string | null) {
  return useQuery({
    queryKey: ['ingest-job', jobId],
    queryFn: () => lexApiClient.getIngestJob(jobId!),
    enabled: Boolean(jobId),
    refetchInterval: (query) => {
      const stage = query.state.data?.data.stage;
      if (stage === 'READY' || stage === 'FAILED') {
        return false;
      }
      return 1200;
    },
  });
}

export function useIngestSampleMutation() {
  return useMutation({
    mutationFn: (opts?: { forceReingest?: boolean; useVisionModel?: boolean }) =>
      lexApiClient.ingestSampleAsync(opts),
  });
}

export function useUploadPdfMutation() {
  return useMutation({
    mutationFn: (payload: { file: File; useVisionModel: boolean }) =>
      lexApiClient.uploadPdfAsync(payload.file, payload.useVisionModel),
  });
}

export function useIngestUrlMutation() {
  return useMutation({
    mutationFn: (payload: { url: string; useVisionModel: boolean }) =>
      lexApiClient.ingestUrlAsync(payload.url, payload.useVisionModel),
  });
}

export function useChatSessions() {
  return useQuery({
    queryKey: ['chat-sessions'],
    queryFn: () => lexApiClient.listSessions(),
    staleTime: 10_000,
  });
}

export function useChatSessionDetail(sessionId: string | null) {
  return useQuery({
    queryKey: ['chat-session-detail', sessionId],
    queryFn: () => lexApiClient.getSession(sessionId!),
    enabled: Boolean(sessionId),
    retry: false,
    staleTime: 5_000,
  });
}

export function useDeleteSessionMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) => lexApiClient.deleteSession(sessionId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['chat-sessions'] });
    },
  });
}

export function useRagQueryMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (params: {
      query: string;
      mode: RetrievalMode;
      vlmEnhanced: boolean;
      docId?: string | null;
      sessionId?: string | null;
    }) => lexApiClient.queryRag(params),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['chat-sessions'] });
    },
  });
}

