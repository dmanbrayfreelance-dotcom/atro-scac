import axios from 'axios';

// API base URL resolution:
//  1. Page opened on this machine (localhost / 127.0.0.1): always use the LOCAL backend, even for a
//     production build (.env.production would otherwise point a local demo at Render).
//       - Vite dev/preview server (5173/5174/4173)        -> http://<host>:8000/api
//       - served by FastAPI itself (any other port, e.g. PORT=8765) -> same origin '/api'
//  2. Deployed (Vercel frontend / Render unified service): VITE_API_BASE_URL from .env.production,
//     falling back to the same origin '/api'.
const resolveApiBase = () => {
  if (typeof window !== 'undefined') {
    const { hostname, port } = window.location;
    if (hostname === 'localhost' || hostname === '127.0.0.1') {
      const VITE_PORTS = ['5173', '5174', '4173'];
      return VITE_PORTS.includes(port) ? `http://${hostname}:8000/api` : '/api';
    }
  }
  return import.meta.env.VITE_API_BASE_URL || '/api';
};

const API_BASE = resolveApiBase();

const api = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
});

export const analyzeContract = async (sourceCode, filename = 'Contract.sol') => {
  const response = await api.post('/analyze', {
    source_code: sourceCode,
    filename: filename,
  });
  return response.data;
};

export const analyzeUploadedFile = async (file) => {
  const formData = new FormData();
  formData.append('file', file);
  const response = await api.post('/analyze/upload', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
  });
  return response.data;
};

export const getSamples = async () => {
  const response = await api.get('/samples');
  return response.data;
};

export const getSampleById = async (id) => {
  const response = await api.get(`/samples/${id}`);
  return response.data;
};

export const getAuditDb = async () => {
  const response = await api.get('/audit-db');
  return response.data;
};

export const addAuditDbEntry = async (entry) => {
  const response = await api.post('/audit-db', entry);
  return response.data;
};

export const getHistory = async () => {
  const response = await api.get('/history');
  return response.data;
};

export const checkHealth = async () => {
  const response = await api.get('/health');
  return response.data;
};

export default api;
