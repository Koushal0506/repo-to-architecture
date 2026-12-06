/**
 * Typed API client for communicating with the FastAPI backend.
 */

// Base URL is read from Vite environment variables, falling back to local dev server
const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.trim() || "http://localhost:8000";

export interface HealthResponse {
  status: string;
  version: string;
}

/**
 * Calls GET /api/health to check if the backend server is reachable.
 * Throws an error if the request fails or returns a non-2xx status.
 */
export async function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE_URL}/api/health`, {
    method: "GET",
    signal,
  });

  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`);
  }

  return (await response.json()) as HealthResponse;
}
