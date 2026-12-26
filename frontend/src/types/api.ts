/** Types aligned strictly with FastAPI Pydantic schemas in backend/app/schemas/chat_schema.py */

export interface SourceCitation {
  source: string;
  document_title: string;
  section: string;
  section_id: string;
}

export interface HealthResponse {
  status: string;
  environment: string;
  gemini_configured: boolean;
  pinecone_configured: boolean;
  models_loaded: boolean;
}

export interface ThreadCreateResponse {
  thread_id: string;
}

export interface ThreadDeleteResponse {
  thread_id: string;
  deleted: boolean;
  message: string;
}

export interface ChatRequest {
  thread_id: string;
  message: string;
}

export interface ChatResponse {
  thread_id: string;
  answer: string;
  sources: SourceCitation[];
}

export interface ApiErrorDetail {
  detail?: string;
}

export interface ApiError {
  status: number | null;
  message: string;
  isThreadExpired: boolean;
  isNetworkError: boolean;
}
