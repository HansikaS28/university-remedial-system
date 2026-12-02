import axios from 'axios';

// Normalize base URL: ensure no trailing slash, and ensure /api/v1 is appended if user only provides the host URL
let rawBaseUrl = (import.meta.env.VITE_API_BASE_URL || '/api/v1').trim();
if (rawBaseUrl.endsWith('/')) {
  rawBaseUrl = rawBaseUrl.slice(0, -1);
}
if (rawBaseUrl.startsWith('http') && !rawBaseUrl.endsWith('/api/v1')) {
  rawBaseUrl = `${rawBaseUrl}/api/v1`;
}

export const API_BASE_URL = rawBaseUrl;

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // Clear token and redirect to login only when leaving protected pages
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      const path = window.location.pathname;
      const isAuthRoute =
        path === '/login' ||
        path.startsWith('/login/') ||
        path.startsWith('/register') ||
        path === '/forgot-password' ||
        path === '/reset-password';
      if (!isAuthRoute) {
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);
