import axios, { AxiosError } from 'axios';
import type {
  ApiError,
  ApiErrorDetail,
  ChatRequest,
  ChatResponse,
  HealthResponse,
  ThreadCreateResponse,
  ThreadDeleteResponse,
} from '../types/api';

/**
 * In local dev, leaving VITE_API_BASE_URL unset routes requests through Vite's proxy
 * (`vite.config.ts`) to http://localhost:8000, avoiding cross-origin issues without
 * touching the backend. In production, set VITE_API_BASE_URL to the deployed API URL.
 */
const configuredBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? '').trim().replace(/\/$/, '');
const baseURL = import.meta.env.DEV && !configuredBaseUrl ? '' : configuredBaseUrl;

export const apiClient = axios.create({
  baseURL,
  timeout: 60000,
  headers: {
    'Content-Type': 'application/json',
  },
});

export function normalizeApiError(error: unknown): ApiError {
  if (axios.isAxiosError<ApiErrorDetail>(error)) {
    const axiosErr: AxiosError<ApiErrorDetail> = error;
    const status = axiosErr.response?.status ?? null;
    const serverDetail = axiosErr.response?.data?.detail;

    if (axiosErr.code === 'ECONNABORTED') {
      return {
        status,
        message: 'The request timed out. Please try again in a moment.',
        isThreadExpired: false,
        isNetworkError: true,
      };
    }

    if (!axiosErr.response) {
      return {
        status: null,
        message: 'Unable to reach the FinBase support service. Please check that the backend is running.',
        isThreadExpired: false,
        isNetworkError: true,
      };
    }

    if (status === 404) {
      return {
        status,
        message:
          'This conversation session has expired (the server may have restarted). Please start a new chat to continue.',
        isThreadExpired: true,
        isNetworkError: false,
      };
    }

    if (status === 422) {
      return {
        status,
        message: serverDetail ?? 'Please enter a valid message.',
        isThreadExpired: false,
        isNetworkError: false,
      };
    }

    if (status === 503) {
      return {
        status,
        message: serverDetail ?? 'The support service is temporarily unavailable. Please try again shortly.',
        isThreadExpired: false,
        isNetworkError: false,
      };
    }

    return {
      status,
      message: serverDetail ?? 'Something went wrong while contacting FinBase Support. Please try again.',
      isThreadExpired: false,
      isNetworkError: false,
    };
  }

  return {
    status: null,
    message: 'An unexpected error occurred. Please try again.',
    isThreadExpired: false,
    isNetworkError: false,
  };
}

export async function healthCheck(): Promise<HealthResponse> {
  const { data } = await apiClient.get<HealthResponse>('/health', { timeout: 8000 });
  return data;
}

export async function createThread(): Promise<ThreadCreateResponse> {
  const { data } = await apiClient.post<ThreadCreateResponse>('/api/threads');
  return data;
}

export async function deleteThread(threadId: string): Promise<ThreadDeleteResponse> {
  const { data } = await apiClient.delete<ThreadDeleteResponse>(
    `/api/threads/${encodeURIComponent(threadId)}`
  );
  return data;
}

/**
 * Send a chat message and return the complete JSON ChatResponse.
 * Note: The existing FastAPI backend does NOT expose SSE or token streaming yet;
 * this function intentionally performs a genuine non-streaming JSON request.
 */
export async function sendMessage(
  threadId: string,
  message: string
): Promise<ChatResponse> {
  const payload: ChatRequest = { thread_id: threadId, message };
  const { data } = await apiClient.post<ChatResponse>('/api/chat', payload);
  return data;
}
