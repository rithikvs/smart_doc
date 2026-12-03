import api from './api';

export const chatService = {
  async getHealth() {
    const [rootRes, healthRes] = await Promise.all([
      api.get('/', { timeout: 5000 }),
      api.get('/api/health', { timeout: 5000 }),
    ]);
    return {
      healthy: healthRes.data?.status === 'healthy',
      geminiStatus: rootRes.data?.gemini_status || 'Inactive',
    };
  },

  async sendMessage({ message, conversationId, documentId }) {
    const payload = {
      message,
      conversation_id: conversationId,
    };
    if (documentId) {
      payload.document_id = documentId;
    }
    const response = await api.post('/api/chat/', payload, { timeout: 90000 });
    return response.data;
  },

  async getConversation(conversationId) {
    const response = await api.get(`/api/chat/conversation/${encodeURIComponent(conversationId)}`);
    return response.data;
  },
};
