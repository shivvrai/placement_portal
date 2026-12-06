/**
 * Axios API client with JWT interceptors.
 * 
 * - Attaches Authorization header automatically
 * - Retries once with refresh token on 401
 * - Falls back to mock data when VITE_USE_MOCKS=true
 */

import axios from 'axios';

export function resolveApiBaseUrl(rawUrl = import.meta.env.VITE_API_URL) {
  const configured = typeof rawUrl === 'string' ? rawUrl.trim() : '';
  if (!configured) {
    return '/api/v1';
  }
  const trimmed = configured.replace(/\/+$/, '');
  if (trimmed.endsWith('/api/v1')) {
    return trimmed;
  }
  if (trimmed.endsWith('/api')) {
    return `${trimmed}/v1`;
  }
  return `${trimmed}/api/v1`;
}

export const BASE_URL = resolveApiBaseUrl();

export const api = axios.create({
  baseURL: BASE_URL,
  headers: { 'Content-Type': 'application/json' },
  timeout: 60000,
});

// ─── Request interceptor — attach token ──────────────────────────
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// ─── Response interceptor — handle 401, refresh ──────────────────
let isRefreshing = false;
let failedQueue = [];

const processQueue = (error, token = null) => {
  failedQueue.forEach(prom => {
    if (error) prom.reject(error);
    else prom.resolve(token);
  });
  failedQueue = [];
};

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    const reqUrl = originalRequest?.url || '';
    const isAuthEndpoint = reqUrl.includes('/auth/login') || reqUrl.includes('/auth/refresh');

    if (error.response?.status === 401 && originalRequest && !originalRequest._retry && !isAuthEndpoint) {
      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          failedQueue.push({ resolve, reject });
        }).then(token => {
          // Mark as retried so a second 401 doesn't start another refresh cycle
          originalRequest._retry = true;
          originalRequest.headers.Authorization = `Bearer ${token}`;
          return api(originalRequest);
        });
      }

      originalRequest._retry = true;
      isRefreshing = true;

      try {
        const refreshToken = localStorage.getItem('refresh_token');
        if (!refreshToken || refreshToken === 'mock_refresh') throw new Error('No refresh token');

        // Call axios directly so a 401 on /auth/refresh never deadlocks behind failedQueue
        const res = await axios.post(`${BASE_URL}/auth/refresh`, { refresh_token: refreshToken });
        const newToken = res.data.access_token;
        localStorage.setItem('access_token', newToken);
        localStorage.setItem('refresh_token', res.data.refresh_token);

        processQueue(null, newToken);
        originalRequest.headers.Authorization = `Bearer ${newToken}`;
        return api(originalRequest);
      } catch (refreshError) {
        processQueue(refreshError, null);
        localStorage.removeItem('access_token');
        localStorage.removeItem('refresh_token');
        localStorage.removeItem('mock_role');
        // Don't bounce visitors off public pages (e.g. shared portfolios) or reload /login itself
        const path = window.location.pathname;
        const isPublicPage = path === '/login' || path.startsWith('/portfolio') || path.startsWith('/reset-password');
        if (!isPublicPage) {
          window.location.href = '/login';
        }
        return Promise.reject(refreshError);
      } finally {
        isRefreshing = false;
      }
    }

    return Promise.reject(error);
  }
);
