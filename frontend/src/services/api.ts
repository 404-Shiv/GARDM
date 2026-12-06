import axios from 'axios';
import type {
  AppSettings,
  ChatHistoryItem,
  ChatResponse,
  DashboardStats,
  DocumentItem,
  DocumentPagesResponse,
  EvaluationRun,
  PipelineEventRecord,
  PipelineJobRecord,
  SearchResponse,
  SystemStatus,
  VerificationResultRecord,
  VerificationSummary,
} from '../types';

export const api = axios.create({
  baseURL: '/api',
  timeout: 180000,
});

export const fetchSystemStatus = async (): Promise<SystemStatus> => {
  const { data } = await api.get<SystemStatus>('/system/status');
  return data;
};

export const fetchDashboardStats = async (): Promise<DashboardStats> => {
  const { data } = await api.get<DashboardStats>('/dashboard');
  return data;
};

export const fetchDocuments = async (
  status?: string,
  search?: string
): Promise<DocumentItem[]> => {
  const { data } = await api.get<DocumentItem[]>('/documents', {
    params: {
      status: status || undefined,
      search: search || undefined,
    },
  });
  return data;
};

export const uploadDocuments = async (
  files: File[],
  onProgress?: (percent: number) => void,
  signal?: AbortSignal
) => {
  const formData = new FormData();
  files.forEach((f) => formData.append('files', f));
  const { data } = await api.post('/documents/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    signal,
    onUploadProgress: (evt) => {
      if (onProgress && evt.total) {
        onProgress(Math.round((evt.loaded * 100) / evt.total));
      }
    },
  });
  return data;
};

export const deleteDocument = async (documentId: string): Promise<void> => {
  await api.delete(`/documents/${documentId}`);
};

export const reindexDocument = async (documentId: string): Promise<DocumentItem> => {
  const { data } = await api.post<DocumentItem>(`/documents/${documentId}/reindex`);
  return data;
};

export const fetchDocumentPages = async (
  documentId: string
): Promise<DocumentPagesResponse> => {
  const { data } = await api.get<DocumentPagesResponse>(`/documents/${documentId}/pages`);
  return data;
};

export const searchDocuments = async (payload: {
  query: string;
  mode: 'hybrid' | 'semantic' | 'keyword';
  top_k: number;
  document_ids?: string[];
}): Promise<SearchResponse> => {
  const { data } = await api.post<SearchResponse>('/search', payload);
  return data;
};

export const askQuestion = async (payload: {
  question: string;
  document_ids?: string[];
  top_k?: number;
  similarity_threshold?: number;
  temperature?: number;
}): Promise<ChatResponse> => {
  const { data } = await api.post<ChatResponse>('/chat', payload);
  return data;
};

export interface StreamDonePayload {
  query_id: string;
  answer_id: string;
  timestamp: string;
  grounded: boolean;
  confidence_score: number;
  citations: ChatResponse['citations'];
  retrieved_chunks: ChatResponse['retrieved_chunks'];
}

export const askQuestionStream = async (
  payload: {
    question: string;
    document_ids?: string[];
    top_k?: number;
    similarity_threshold?: number;
    temperature?: number;
  },
  onToken: (token: string) => void,
  onDone: (meta: StreamDonePayload) => void,
  onStage?: (stage: string, detail?: string) => void
): Promise<void> => {
  const resp = await fetch('/api/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!resp.ok || !resp.body) {
    throw new Error(`Stream request failed (${resp.status})`);
  }
  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n\n');
    buffer = lines.pop() || '';
    for (const block of lines) {
      const dataLine = block
        .split('\n')
        .find((ln) => ln.startsWith('data: '));
      if (!dataLine) continue;
      const evt = JSON.parse(dataLine.slice(6));
      if (evt.type === 'stage' && evt.stage && onStage) {
        onStage(evt.stage, evt.detail);
      } else if (evt.type === 'token' && evt.content) {
        onToken(evt.content);
      } else if (evt.type === 'done') {
        onDone(evt as StreamDonePayload);
      } else if (evt.type === 'error') {
        throw new Error(evt.error || 'Streaming generation error');
      }
    }
  }
};

export const fetchChatHistory = async (limit = 50): Promise<ChatHistoryItem[]> => {
  const { data } = await api.get<ChatHistoryItem[]>('/chat/history', {
    params: { limit },
  });
  return data;
};

export const clearChatHistory = async (): Promise<void> => {
  await api.delete('/chat/history');
};

export const fetchEvaluationDatasets = async (): Promise<string[]> => {
  const { data } = await api.get<{ datasets: string[] }>('/evaluation/datasets');
  return data.datasets;
};

export const runEvaluation = async (payload: {
  dataset_name: string;
  top_k: number;
  use_llm: boolean;
}): Promise<EvaluationRun> => {
  const { data } = await api.post<EvaluationRun>('/evaluation/run', payload);
  return data;
};

export const fetchLatestEvaluation = async (): Promise<{
  has_results: boolean;
  latest: EvaluationRun | null;
}> => {
  const { data } = await api.get('/evaluation/results');
  return data;
};

export const fetchEvaluationHistory = async (): Promise<EvaluationRun[]> => {
  const { data } = await api.get<EvaluationRun[]>('/evaluation/history');
  return data;
};

export const fetchSettings = async (): Promise<AppSettings> => {
  const { data } = await api.get<AppSettings>('/settings');
  return data;
};

export const updateSettings = async (
  payload: Partial<AppSettings> & { confirm_embedding_model_change?: boolean }
): Promise<AppSettings> => {
  const { data } = await api.put<AppSettings>('/settings', payload);
  return data;
};

export const fetchPipelineJobs = async (params?: {
  job_type?: string;
  status?: string;
  limit?: number;
}): Promise<PipelineJobRecord[]> => {
  const { data } = await api.get<PipelineJobRecord[]>('/pipeline/jobs', { params });
  return data;
};

export const fetchActivePipelineJobs = async (): Promise<PipelineJobRecord[]> => {
  const { data } = await api.get<PipelineJobRecord[]>('/pipeline/active');
  return data;
};

export const fetchPipelineJob = async (jobId: string): Promise<PipelineJobRecord> => {
  const { data } = await api.get<PipelineJobRecord>(`/pipeline/jobs/${jobId}`);
  return data;
};

export const fetchPipelineEvents = async (
  jobId: string,
  afterSeqId = 0
): Promise<PipelineEventRecord[]> => {
  const { data } = await api.get<PipelineEventRecord[]>(
    `/pipeline/jobs/${jobId}/events`,
    { params: { after_seq_id: afterSeqId } }
  );
  return data;
};

export const fetchJobVerifications = async (
  jobId: string
): Promise<VerificationResultRecord[]> => {
  const { data } = await api.get<VerificationResultRecord[]>(
    `/pipeline/verification/${jobId}`
  );
  return data;
};

export const fetchVerificationSummary = async (): Promise<VerificationSummary> => {
  const { data } = await api.get<VerificationSummary>('/verification/summary');
  return data;
};

export const cancelPipelineJob = async (jobId: string) => {
  const { data } = await api.post(`/pipeline/jobs/${jobId}/cancel`);
  return data;
};

export const retryPipelineJob = async (jobId: string) => {
  const { data } = await api.post(`/pipeline/jobs/${jobId}/retry`);
  return data;
};
