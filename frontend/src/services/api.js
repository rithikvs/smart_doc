import axios from 'axios';
import { auth } from '../config/firebase';

export const API_BASE_URL =
  process.env.REACT_APP_API_URL !== undefined
    ? process.env.REACT_APP_API_URL.replace(/\/+$/, '')
    : 'https://smartdoc-production.up.railway.app';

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
