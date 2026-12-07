import axios from 'axios';
import { auth } from '../config/firebase';

const DEFAULT_PRODUCTION_API_URL = 'https://smart-doc-3-0uoa.onrender.com';

const rawEnvApiUrl = (process.env.REACT_APP_API_URL || '')
  .trim()
  .replace(/\/+$/, '');

function resolveApiConfig() {
  if (process.env.NODE_ENV === 'production') {
    const isLoopback =
      rawEnvApiUrl.includes('://localhost') || rawEnvApiUrl.includes('://127.0.0.1');
    if (isLoopback) {
      return {
        baseUrl: '',
        configured: false,
        error:
          'Production backend URL (REACT_APP_API_URL) cannot point to localhost or 127.0.0.1. Set REACT_APP_API_URL to your public HTTPS Render backend URL in Vercel and redeploy.',
      };
    }
    return {
      baseUrl: rawEnvApiUrl || DEFAULT_PRODUCTION_API_URL,
      configured: true,
      error: '',
    };
  }

  const isBrowserLanHttp =
    typeof window !== 'undefined' &&
    window.location.protocol === 'http:' &&
    Boolean(window.location.hostname) &&
    window.location.hostname !== 'localhost' &&
    window.location.hostname !== '127.0.0.1';

  const pointsToLoopback =
    rawEnvApiUrl.includes('://localhost') || rawEnvApiUrl.includes('://127.0.0.1');

  if (isBrowserLanHttp && (!rawEnvApiUrl || pointsToLoopback)) {
    return {
      baseUrl: `http://${window.location.hostname}:8000`,
      configured: true,
      error: '',
    };
  }

  return {
    baseUrl: rawEnvApiUrl || 'http://localhost:8000',
    configured: true,
    error: '',
  };
}

const resolved = resolveApiConfig();

export const API_BASE_URL = resolved.baseUrl;
export const IS_API_URL_CONFIGURED = resolved.configured;
export const API_CONFIG_ERROR = resolved.error;

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 90000,
});

let onUnauthorizedHandler = null;

export function registerUnauthorizedHandler(handler) {
  onUnauthorizedHandler = handler;
}

api.interceptors.request.use(
  async (config) => {
    if (!IS_API_URL_CONFIGURED) {
      return Promise.reject(new Error(API_CONFIG_ERROR));
    }
    if (auth?.currentUser) {
      try {
        const token = await auth.currentUser.getIdToken();
        if (token) {
          config.headers = config.headers || {};
          config.headers.Authorization = `Bearer ${token}`;
        }
      } catch (err) {
        console.warn('Unable to retrieve Firebase ID token:', err);
      }
    }
    return config;
  },
  (error) => Promise.reject(error)
);

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    if (
      error.response?.status === 401 &&
      originalRequest &&
      !originalRequest._retriedAuth &&
      auth?.currentUser
    ) {
      originalRequest._retriedAuth = true;
      try {
        const refreshedToken = await auth.currentUser.getIdToken(true);
        if (refreshedToken) {
          originalRequest.headers = originalRequest.headers || {};
          originalRequest.headers.Authorization = `Bearer ${refreshedToken}`;
          return api(originalRequest);
        }
      } catch (refreshErr) {
        console.warn('Token refresh failed after 401:', refreshErr);
      }
      onUnauthorizedHandler?.();
    }
    return Promise.reject(error);
  }
);

export default api;
