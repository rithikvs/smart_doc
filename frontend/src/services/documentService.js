import api, { API_BASE_URL } from './api';

export const documentService = {
  async listDocuments() {
    const response = await api.get('/api/documents/list', { timeout: 15000 });
    return response.data?.documents || [];
  },

  async getDocumentStatus(documentId) {
    const response = await api.get(`/api/documents/${encodeURIComponent(documentId)}`, { timeout: 15000 });
    return response.data;
  },

  async uploadDocument(file, onUploadProgress, signal) {
    const formData = new FormData();
    formData.append('file', file);

    const response = await api.post('/api/documents/upload', formData, {
      timeout: 180000,
      onUploadProgress,
      signal,
    });
    return response.data;
  },

  async retryProcessing(documentId) {
    const response = await api.post(`/api/documents/${encodeURIComponent(documentId)}/retry`, {}, { timeout: 20000 });
    return response.data;
  },

  async renameDocument(fileRef, filename) {
    const response = await api.patch(`/api/documents/file/${encodeURIComponent(fileRef)}`, { filename });
    return response.data;
  },

  async deleteDocument(fileRef) {
    const response = await api.delete(`/api/documents/file/${encodeURIComponent(fileRef)}`);
    return response.data;
  },

  async deleteAllDocuments() {
    const response = await api.delete('/api/documents/all');
    return response.data;
  },

  async fetchDocumentBlobUrl(fileRef) {
    const response = await api.get(`/api/documents/file/${encodeURIComponent(fileRef)}`, {
      responseType: 'blob',
      timeout: 60000,
    });
    return URL.createObjectURL(response.data);
  },

  async fetchDocumentText(fileRef) {
    const response = await api.get(`/api/documents/file/${encodeURIComponent(fileRef)}`, {
      responseType: 'text',
      timeout: 30000,
    });
    return typeof response.data === 'string' ? response.data : '';
  },

  async downloadOriginal(fileRef, filename) {
    const response = await api.get(`/api/documents/file/${encodeURIComponent(fileRef)}?download=1`, {
      responseType: 'blob',
      timeout: 60000,
    });
    const url = URL.createObjectURL(response.data);
    const a = window.document.createElement('a');
    a.href = url;
    a.download = filename || 'document';
    window.document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },

  getDocumentFileUrl(fileRef) {
    return `${API_BASE_URL}/api/documents/file/${encodeURIComponent(fileRef)}`;
  },
};
