import axios from "axios";
import { clearAuthSession, getAuthHeaders, getAuthToken } from "./auth";

// Setup base configuration for Axios
const apiClient = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8080/api/v1",
  headers: {
    "Content-Type": "application/json",
  },
  // 30s to handle Neon serverless cold-starts (~5-9s on first request after inactivity)
  timeout: 30000,
  // Prevent silent failures when axios doesn't re-POST on 307 redirects.
  // All URLs should include trailing slashes to match FastAPI routes directly.
  maxRedirects: 0,
});

apiClient.interceptors.request.use((config) => {
  const token = getAuthToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Interceptor for responses to handle auth redirects
apiClient.interceptors.response.use(
  (response) => {
    return response;
  },
  (error) => {
    if (
      typeof window !== "undefined" &&
      error?.response?.status === 401 &&
      !window.location.pathname.startsWith("/login") &&
      !window.location.pathname.startsWith("/register")
    ) {
      clearAuthSession();
      window.location.href = "/login";
    }
    console.error("API Error:", error.response?.data || error.message);
    return Promise.reject(error);
  }
);

/** REST base URL (without trailing slash) — use for direct fetch() calls */
export const apiBaseUrl =
  (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8080/api/v1").replace(/\/$/, "");

/** WebSocket base URL — use for new WebSocket(...) calls */
export const wsBaseUrl =
  (process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8080").replace(/\/$/, "");

/** fetch() wrapper that automatically attaches the Bearer auth token */
export async function authFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const auth = getAuthHeaders();
  if (auth.Authorization && !headers.has("Authorization")) {
    headers.set("Authorization", auth.Authorization);
  }
  const response = await fetch(input, { ...init, headers });
  if (
    typeof window !== "undefined" &&
    response.status === 401 &&
    !window.location.pathname.startsWith("/login") &&
    !window.location.pathname.startsWith("/register")
  ) {
    clearAuthSession();
    window.location.href = "/login";
  }
  return response;
}

export default apiClient;
