import axios from 'axios';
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

  async authorizeUpload({ filename, contentType, fileSize }, signal) {
    const response = await api.post(
      '/api/documents/upload/authorize',
      { filename, content_type: contentType || null, file_size: fileSize },
      { timeout: 20000, signal }
    );
    return response.data;
  },

  async uploadToPresignedUrl(uploadUrl, file, contentType, onUploadProgress, signal) {
    await axios.put(uploadUrl, file, {
      headers: {
        'Content-Type': contentType || file.type || 'application/octet-stream',
      },
      timeout: 300000,
      onUploadProgress,
      signal,
    });
  },

  async completeUpload(documentId, signal) {
    const response = await api.post(
      '/api/documents/upload/complete',
      { document_id: documentId },
      { timeout: 60000, signal }
    );
    return response.data;
  },

  async abortUpload(documentId) {
    if (!documentId) return null;
    try {
      const response = await api.post('/api/documents/upload/abort', { document_id: documentId }, { timeout: 10000 });
      return response.data;
    } catch {
      return null;
    }
  },

  async uploadDocumentMultipart(file, onUploadProgress, signal) {
    const formData = new FormData();
    formData.append('file', file);

    const response = await api.post('/api/documents/upload', formData, {
      timeout: 180000,
      onUploadProgress,
      signal,
    });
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
