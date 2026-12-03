import { useState, useEffect, useCallback, useRef, useMemo } from 'react';
import { useLocalStorage } from './useLocalStorage';
import { chatService } from '../services/chatService';
import { formatTimeNow } from '../utils/formatters';

function createConversationShell() {
  return {
    id: `conv-${Date.now()}`,
    title: 'New Conversation',
    date: 'Today',
    messages: [],
  };
}

export function useChat({ onToast }) {
  const [conversations, setConversations] = useLocalStorage('smartdoc_conversations', () => [
    createConversationShell(),
  ]);
  const [activeConvId, setActiveConvId] = useState(() => conversations[0]?.id || 'default');
  const [loading, setLoading] = useState(false);
  const [elapsedTimer, setElapsedTimer] = useState('0.0');

  const isSendingRef = useRef(false);
  const timerIntervalRef = useRef(null);

  // Ensure activeConvId always points to an existing conversation
  const activeConversation = useMemo(() => {
    return conversations.find((c) => c.id === activeConvId) || conversations[0];
  }, [conversations, activeConvId]);

  useEffect(() => {
    if (activeConversation && activeConversation.id !== activeConvId) {
      setActiveConvId(activeConversation.id);
    }
  }, [activeConversation, activeConvId]);

  const messages = useMemo(
    () => activeConversation?.messages || [],
    [activeConversation]
  );

  // Live timer while waiting for Gemini
  useEffect(() => {
    if (loading) {
      const start = performance.now();
      setElapsedTimer('0.0');
      timerIntervalRef.current = setInterval(() => {
        setElapsedTimer(((performance.now() - start) / 1000).toFixed(1));
      }, 100);
    } else {
      if (timerIntervalRef.current) {
        clearInterval(timerIntervalRef.current);
        timerIntervalRef.current = null;
      }
      setElapsedTimer('0.0');
    }
    return () => {
      if (timerIntervalRef.current) {
        clearInterval(timerIntervalRef.current);
        timerIntervalRef.current = null;
      }
    };
  }, [loading]);

  const appendMessage = useCallback((targetConvId, messageObj) => {
    setConversations((prev) =>
      prev.map((conv) => {
        if (conv.id !== targetConvId) return conv;
        const nextMessages = [...conv.messages, messageObj];
        let nextTitle = conv.title;
        if (
          conv.title === 'New Conversation' &&
          messageObj.role === 'user' &&
          messageObj.content.trim()
        ) {
          const clean = messageObj.content.trim();
          nextTitle = clean.length > 36 ? `${clean.slice(0, 36)}...` : clean;
        }
        return { ...conv, title: nextTitle, date: 'Today', messages: nextMessages };
      })
    );
  }, [setConversations]);

  const createNewChat = useCallback(() => {
    const newConv = createConversationShell();
    setConversations((prev) => [newConv, ...prev]);
    setActiveConvId(newConv.id);
    return newConv.id;
  }, [setConversations]);

  const deleteConversation = useCallback(
    (convId) => {
      setConversations((prev) => {
        const remaining = prev.filter((c) => c.id !== convId);
        if (remaining.length === 0) {
          const fresh = createConversationShell();
          setActiveConvId(fresh.id);
          return [fresh];
        }
        if (activeConvId === convId) {
          setActiveConvId(remaining[0].id);
        }
        return remaining;
      });
      onToast?.('Conversation removed.', 'info');
    },
    [activeConvId, onToast, setConversations]
  );

  const sendMessage = useCallback(
    async ({ text, documentId = null, documentFilename = null }) => {
      const trimmed = (text || '').trim();
      if (!trimmed || isSendingRef.current) return false;

      const convId = activeConversation?.id || createNewChat();
      isSendingRef.current = true;
      setLoading(true);

      const userMsg = {
        id: `msg-u-${Date.now()}`,
        role: 'user',
        content: trimmed,
        timestamp: formatTimeNow(),
      };
      appendMessage(convId, userMsg);

      const startTime = performance.now();
      try {
        const data = await chatService.sendMessage({
          message: trimmed,
          conversationId: convId,
          documentId: documentId || undefined,
        });

        const duration = ((performance.now() - startTime) / 1000).toFixed(1);
        appendMessage(convId, {
          id: `msg-a-${Date.now()}`,
          role: 'assistant',
          content: data.response,
          sources: data.sources || [],
          documentId: documentId || null,
          documentFilename: documentFilename || null,
          timestamp: formatTimeNow(),
          duration: `${duration}s`,
        });
        return true;
      } catch (err) {
        const duration = ((performance.now() - startTime) / 1000).toFixed(1);
        const detail =
          err.response?.data?.detail ||
          (err.code === 'ECONNABORTED'
            ? 'Request timed out while waiting for the model.'
            : err.request
              ? 'Cannot reach the backend server on http://localhost:8000.'
              : err.message || 'Unknown error occurred.');

        appendMessage(convId, {
          id: `msg-e-${Date.now()}`,
          role: 'assistant',
          content: `**Request Error:** ${detail}`,
          isError: true,
          sources: [],
          timestamp: formatTimeNow(),
          duration: `${duration}s`,
        });
        onToast?.(detail, 'error');
        return false;
      } finally {
        isSendingRef.current = false;
        setLoading(false);
      }
    },
    [activeConversation, appendMessage, createNewChat, onToast]
  );

  const regenerateResponse = useCallback(
    async ({ msgId, documentId = null, documentFilename = null }) => {
      if (isSendingRef.current || !activeConversation) return;

      const msgIndex = activeConversation.messages.findIndex((m) => m.id === msgId);
      if (msgIndex === -1) return;

      let prevUserText = null;
      for (let i = msgIndex - 1; i >= 0; i--) {
        if (activeConversation.messages[i].role === 'user') {
          prevUserText = activeConversation.messages[i].content;
          break;
        }
      }
      if (!prevUserText) {
        onToast?.('No previous prompt found to regenerate.', 'warning');
        return;
      }

      const convId = activeConversation.id;
      const targetDocId = documentId ?? activeConversation.messages[msgIndex]?.documentId ?? null;
      const targetDocFilename =
        documentFilename ?? activeConversation.messages[msgIndex]?.documentFilename ?? null;

      isSendingRef.current = true;
      setLoading(true);
      const startTime = performance.now();

      try {
        const data = await chatService.sendMessage({
          message: prevUserText,
          conversationId: convId,
          documentId: targetDocId || undefined,
        });

        const duration = ((performance.now() - startTime) / 1000).toFixed(1);
        setConversations((prev) =>
          prev.map((c) => {
            if (c.id !== convId) return c;
            return {
              ...c,
              messages: c.messages.map((m) =>
                m.id === msgId
                  ? {
                      ...m,
                      content: data.response,
                      sources: data.sources || [],
                      documentId: targetDocId,
                      documentFilename: targetDocFilename,
                      isError: false,
                      timestamp: formatTimeNow(),
                      duration: `${duration}s`,
                    }
                  : m
              ),
            };
          })
        );
      } catch (err) {
        const detail = err.response?.data?.detail || err.message || 'Regeneration failed.';
        onToast?.(detail, 'error');
      } finally {
        isSendingRef.current = false;
        setLoading(false);
      }
    },
    [activeConversation, onToast, setConversations]
  );

  const toggleFeedback = useCallback(
    (msgId, type) => {
      if (!activeConversation) return;
      const convId = activeConversation.id;
      setConversations((prev) =>
        prev.map((c) => {
          if (c.id !== convId) return c;
          return {
            ...c,
            messages: c.messages.map((m) => {
              if (m.id !== msgId) return m;
              if (type === 'like') return { ...m, liked: !m.liked, disliked: false };
              return { ...m, disliked: !m.disliked, liked: false };
            }),
          };
        })
      );
    },
    [activeConversation, setConversations]
  );

  const deleteMessage = useCallback(
    (msgId) => {
      if (!activeConversation) return;
      const convId = activeConversation.id;
      setConversations((prev) =>
        prev.map((c) =>
          c.id === convId ? { ...c, messages: c.messages.filter((m) => m.id !== msgId) } : c
        )
      );
    },
    [activeConversation, setConversations]
  );

  const addSystemNotice = useCallback(
    (filename, docId) => {
      const convId = activeConversation?.id || createNewChat();
      appendMessage(convId, {
        id: `msg-sys-${Date.now()}`,
        role: 'assistant',
        content: `Document **${filename}** is indexed and ready. Ask any question or request a summary with page citations.`,
        documentId: docId,
        documentFilename: filename,
        sources: ['Document'],
        timestamp: formatTimeNow(),
        duration: null,
      });
    },
    [activeConversation, appendMessage, createNewChat]
  );

  return {
    conversations,
    activeConvId,
    setActiveConvId,
    activeConversation,
    messages,
    loading,
    elapsedTimer,
    createNewChat,
    deleteConversation,
    sendMessage,
    regenerateResponse,
    toggleFeedback,
    deleteMessage,
    addSystemNotice,
  };
}
