import api, { API_BASE_URL } from './api';

export const documentService = {
  async listDocuments() {
    const response = await api.get('/api/documents/list', { timeout: 15000 });
    return response.data?.documents || [];
  },

  async uploadDocument(file, onUploadProgress) {
    const formData = new FormData();
    formData.append('file', file);

    const response = await api.post('/api/documents/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 180000,
      onUploadProgress,
    });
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

  getDocumentFileUrl(fileRef) {
    return `${API_BASE_URL}/api/documents/file/${encodeURIComponent(fileRef)}`;
  },
};
