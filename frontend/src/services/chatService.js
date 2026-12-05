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
      database: rootRes.data?.database || 'PostgreSQL',
    };
  },

  async listConversations() {
    const response = await api.get('/api/chat/conversations', { timeout: 15000 });
    return response.data?.conversations || [];
  },

  async createConversation({ title = 'New Conversation', documentId = null } = {}) {
    const payload = { title };
    if (documentId) payload.document_id = documentId;
    const response = await api.post('/api/chat/conversations', payload, { timeout: 15000 });
    return response.data;
  },

  async getConversation(conversationId) {
    const response = await api.get(
      `/api/chat/conversation/${encodeURIComponent(conversationId)}`,
      { timeout: 15000 }
    );
    return response.data;
  },

  async renameConversation(conversationId, title) {
    const response = await api.patch(
      `/api/chat/conversation/${encodeURIComponent(conversationId)}`,
      { title },
      { timeout: 15000 }
    );
    return response.data;
  },

  async deleteConversation(conversationId) {
    const response = await api.delete(
      `/api/chat/conversation/${encodeURIComponent(conversationId)}`,
      { timeout: 15000 }
    );
    return response.data;
  },

  async sendMessage({
    message,
    conversationId = null,
    documentId = null,
    regenerate = false,
    replaceMessageId = null,
  }) {
    const payload = {
      message,
      conversation_id: conversationId || null,
      regenerate: Boolean(regenerate),
    };
    if (documentId) {
      payload.document_id = documentId;
    }
    if (replaceMessageId) {
      payload.replace_message_id = replaceMessageId;
    }
    const response = await api.post('/api/chat/', payload, { timeout: 90000 });
    return response.data;
  },

  async updateMessageFeedback(messageId, feedback) {
    const response = await api.patch(
      `/api/chat/messages/${encodeURIComponent(messageId)}/feedback`,
      { feedback },
      { timeout: 10000 }
    );
    return response.data;
  },

  async deleteMessage(messageId) {
    const response = await api.delete(
      `/api/chat/messages/${encodeURIComponent(messageId)}`,
      { timeout: 10000 }
    );
    return response.data;
  },

  async transcribeVoice(audioBlob, filename = 'voice_message.webm') {
    const formData = new FormData();
    formData.append('audio', audioBlob, filename);
    const response = await api.post('/api/chat/transcribe', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 45000,
    });
    return response.data?.transcript || '';
  },
};
