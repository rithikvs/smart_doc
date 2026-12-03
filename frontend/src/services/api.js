import axios from 'axios';

export const API_BASE_URL =
  process.env.REACT_APP_API_URL !== undefined
    ? process.env.REACT_APP_API_URL.replace(/\/+$/, '')
    : 'https://smartdoc-production.up.railway.app';

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 90000,
});

export default api;
