export interface ComponentStatus {
  available: boolean;
  message: string;
  details: Record<string, unknown>;
}

export interface SystemStatus {
  backend: ComponentStatus;
  ollama: ComponentStatus;
  llm_model: ComponentStatus;
  embedding_model: ComponentStatus;
  database: ComponentStatus;
  index: ComponentStatus;
  storage: ComponentStatus;
}

export interface DocumentItem {
  document_id: string;
  filename: string;
  original_filename: string;
  file_hash: string;
  file_size: number;
  upload_timestamp: string;
  processing_status: string;
  error_message?: string | null;
  page_count: number;
  chunk_count: number;
  indexing_timestamp?: string | null;
  title?: string | null;
  metadata: Record<string, unknown>;
}

export interface DocumentPage {
  document_id: string;
  document_name: string;
  page_number: number;
  content: string;
  is_empty: boolean;
  image_only: boolean;
}

export interface DocumentPagesResponse {
  document_id: string;
  document_name: string;
  total_pages: number;
  pages: DocumentPage[];
}

export interface SearchResult {
  chunk_id: string;
  document_id: string;
  document_name: string;
  page_number: number;
  chunk_index: number;
  content: string;
  score: number;
  semantic_score?: number | null;
  semantic_rank?: number | null;
  bm25_score?: number | null;
  bm25_rank?: number | null;
  rrf_score?: number | null;
  retrieval_method: string;
}

export interface SearchResponse {
  query: string;
  mode: 'hybrid' | 'semantic' | 'keyword';
  total_results: number;
  results: SearchResult[];
}

export interface CitationItem {
  citation_id: string;
  document_id: string;
  document_name: string;
  chunk_id: string;
  page_number: number;
  excerpt: string;
  score: number;
  verified: boolean;
}

export interface RetrievedChunkDebug {
  chunk_id: string;
  document_id: string;
  document_name: string;
  page_number: number;
  content: string;
  score: number;
  semantic_rank?: number | null;
  bm25_rank?: number | null;
  retrieval_method: string;
}

export interface ChatResponse {
  query_id: string;
  answer_id: string;
  question: string;
  answer: string;
  model_name: string;
  grounded: boolean;
  confidence_score: number;
  citations: CitationItem[];
  retrieved_chunks: RetrievedChunkDebug[];
  timestamp: string;
}

export interface ChatHistoryItem {
  query_id: string;
  question: string;
  timestamp: string;
  selected_document_ids: string[];
  answer_id: string;
  answer_text: string;
  model_name: string;
  grounded: boolean;
  confidence_score: number;
  generation_timestamp: string;
  citations: CitationItem[];
}

export interface DashboardStats {
  total_documents: number;
  indexed_documents: number;
  failed_documents: number;
  total_pages: number;
  total_chunks: number;
  total_queries: number;
  llm_model: string;
  embedding_model: string;
  storage_bytes: number;
  recent_documents: DocumentItem[];
  recent_queries: ChatHistoryItem[];
}

export interface EvaluationRun {
  run_id: string;
  test_dataset: string;
  total_questions: number;
  correct_answers: number;
  incorrect_answers: number;
  retrieval_failures: number;
  citation_failures: number;
  overall_score: number;
  metrics: Record<string, number>;
  details: Array<Record<string, unknown>>;
  config: Record<string, unknown>;
  timestamp: string;
}

export interface AppSettings {
  app_name: string;
  ollama_base_url: string;
  llm_model: string;
  llm_timeout_seconds: number;
  llm_temperature: number;
  llm_max_tokens: number;
  embedding_model: string;
  embedding_dimension: number;
  embedding_batch_size: number;
  chunk_size_tokens: number;
  chunk_overlap_tokens: number;
  retrieval_top_k: number;
  rrf_constant: number;
  context_max_chunks: number;
  context_max_chars: number;
  similarity_threshold: number;
  max_upload_size_mb: number;
  uploads_dir?: string;
  indexes_dir?: string;
  db_path?: string;
}

export interface PipelineStageRecord {
  stage_id: string;
  job_id: string;
  stage_name: string;
  stage_order: number;
  stage_status: string;
  started_at?: string | null;
  completed_at?: string | null;
  duration_ms?: number | null;
  input_count: number;
  output_count: number;
  verification_status: string;
  error_message?: string | null;
  stage_metadata: Record<string, unknown>;
}

export interface PipelineEventRecord {
  seq_id: number;
  event_id: string;
  job_id: string;
  stage_id?: string | null;
  event_type: string;
  event_message: string;
  timestamp: string;
  metadata: Record<string, unknown>;
}

export interface VerificationResultRecord {
  verification_id: string;
  job_id: string;
  stage_id?: string | null;
  category: string;
  check_name: string;
  description: string;
  actual_result: string;
  expected_result: string;
  status: string;
  failure_explanation?: string | null;
  timestamp: string;
}

export interface PipelineJobRecord {
  job_id: string;
  job_type: 'ingestion' | 'qa' | string;
  document_id?: string | null;
  query_id?: string | null;
  title: string;
  overall_status: string;
  current_stage?: string | null;
  progress_current: number;
  progress_total: number;
  progress_percent?: number | null;
  cancel_requested: boolean;
  retry_count: number;
  max_retries: number;
  error_category?: string | null;
  error_message?: string | null;
  created_at: string;
  started_at?: string | null;
  updated_at: string;
  completed_at?: string | null;
  metadata: Record<string, unknown>;
  stages: PipelineStageRecord[];
}

export interface VerificationSummary {
  total_checks: number;
  passed: number;
  failed: number;
  warnings: number;
  pending: number;
  by_category: Record<string, Record<string, number>>;
  recent_checks: VerificationResultRecord[];
}
