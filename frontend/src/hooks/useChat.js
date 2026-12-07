import { useState, useEffect, useCallback, useRef, useMemo } from 'react';
import { chatService } from '../services/chatService';
import { formatTimeNow } from '../utils/formatters';

function formatConvDateLabel(isoDate) {
  if (!isoDate) return 'Today';
  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) return 'Recent';

  const now = new Date();
  const isToday =
    parsed.getFullYear() === now.getFullYear() &&
    parsed.getMonth() === now.getMonth() &&
    parsed.getDate() === now.getDate();
  if (isToday) return 'Today';

  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  const isYesterday =
    parsed.getFullYear() === yesterday.getFullYear() &&
    parsed.getMonth() === yesterday.getMonth() &&
    parsed.getDate() === yesterday.getDate();
  if (isYesterday) return 'Yesterday';

  return parsed.toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' });
}

function formatMessageTime(isoDate) {
  if (!isoDate) return formatTimeNow();
  const parsed = new Date(isoDate);
  if (Number.isNaN(parsed.getTime())) return formatTimeNow();
  return parsed.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function mapServerMessage(m) {
  return {
    id: m.id,
    role: m.role,
    content: m.content,
    sources: m.sources || [],
    documentId: m.document_id || null,
    documentFilename: m.document_filename || null,
    liked: m.feedback === 'like',
    disliked: m.feedback === 'dislike',
    duration: m.duration || null,
    isError: Boolean(m.is_error),
    timestamp: formatMessageTime(m.created_at),
  };
}

function mapServerConversation(c, existing = null) {
  return {
    id: c.id,
    title: c.title || 'New Conversation',
    date: formatConvDateLabel(c.updated_at || c.created_at),
    updatedAt: c.updated_at || c.created_at,
    documentId: c.document_id || null,
    messages: existing?.messages || [],
    messagesLoaded: existing?.messagesLoaded || false,
  };
}

export function useChat({ onToast }) {
  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState(null);
  const [loadingConversations, setLoadingConversations] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [loading, setLoading] = useState(false);
  const [elapsedTimer, setElapsedTimer] = useState('0.0');

  const isSendingRef = useRef(false);
  const timerIntervalRef = useRef(null);

  const activeConversation = useMemo(() => {
    if (!activeConvId) return null;
    return conversations.find((c) => c.id === activeConvId) || null;
  }, [conversations, activeConvId]);

  const messages = useMemo(
    () => activeConversation?.messages || [],
    [activeConversation]
  );

  const loadConversationMessages = useCallback(async (convId) => {
    if (!convId) return;
    setLoadingMessages(true);
    try {
      const detail = await chatService.getConversation(convId);
      const hydrated = (detail.messages || []).map(mapServerMessage);
      setConversations((prev) =>
        prev.map((c) =>
          c.id === convId
            ? {
                ...c,
                title: detail.title || c.title,
                date: formatConvDateLabel(detail.updated_at || detail.created_at),
                messages: hydrated,
                messagesLoaded: true,
              }
            : c
        )
      );
    } catch (err) {
      console.error('Failed to load conversation messages:', err);
      onToast?.(err.response?.data?.detail || 'Failed to load conversation history.', 'error');
    } finally {
      setLoadingMessages(false);
    }
  }, [onToast]);

  const fetchConversations = useCallback(async () => {
    setLoadingConversations(true);
    try {
      const list = await chatService.listConversations();
      if (list.length > 0) {
        const mapped = list.map((item) => mapServerConversation(item));
        setConversations(mapped);
        const firstId = mapped[0].id;
        setActiveConvId(firstId);
        await loadConversationMessages(firstId);
      } else {
        setConversations([]);
        setActiveConvId(null);
      }
    } catch (err) {
      console.error('Failed to fetch conversations:', err);
    } finally {
      setLoadingConversations(false);
    }
  }, [loadConversationMessages]);

  useEffect(() => {
    fetchConversations();
  }, [fetchConversations]);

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

  const selectConversation = useCallback(
    async (convId) => {
      setActiveConvId(convId);
      const target = conversations.find((c) => c.id === convId);
      if (target && !target.messagesLoaded) {
        await loadConversationMessages(convId);
      }
    },
    [conversations, loadConversationMessages]
  );

  const createNewChat = useCallback(async () => {
    try {
      const created = await chatService.createConversation({ title: 'New Conversation' });
      const mapped = {
        ...mapServerConversation(created),
        messages: [],
        messagesLoaded: true,
      };
      setConversations((prev) => [mapped, ...prev]);
      setActiveConvId(mapped.id);
      return mapped.id;
    } catch (err) {
      onToast?.(err.response?.data?.detail || 'Could not create conversation.', 'error');
      return null;
    }
  }, [onToast]);

  const renameConversation = useCallback(
    async (convId, rawTitle) => {
      const cleanTitle = (rawTitle || '').trim();
      if (!cleanTitle) return false;

      try {
        const updated = await chatService.renameConversation(convId, cleanTitle);
        setConversations((prev) =>
          prev.map((c) =>
            c.id === convId
              ? {
                  ...c,
                  title: updated.title,
                  date: formatConvDateLabel(updated.updated_at || updated.created_at),
                }
              : c
          )
        );
        onToast?.('Conversation renamed.', 'success');
        return true;
      } catch (err) {
        onToast?.(err.response?.data?.detail || 'Failed to rename conversation.', 'error');
        return false;
      }
    },
    [onToast]
  );

  const deleteConversation = useCallback(
    async (convId) => {
      try {
        await chatService.deleteConversation(convId);
        let nextActiveId = null;
        let needsLoad = false;

        setConversations((prev) => {
          const remaining = prev.filter((c) => c.id !== convId);
          if (activeConvId === convId && remaining.length > 0) {
            nextActiveId = remaining[0].id;
            needsLoad = !remaining[0].messagesLoaded;
          } else if (activeConvId === convId) {
            nextActiveId = null;
          } else {
            nextActiveId = activeConvId;
          }
          return remaining;
        });

        if (activeConvId === convId) {
          setActiveConvId(nextActiveId);
          if (nextActiveId && needsLoad) {
            loadConversationMessages(nextActiveId);
          }
        }
        onToast?.('Conversation deleted.', 'info');
      } catch (err) {
        onToast?.(err.response?.data?.detail || 'Failed to delete conversation.', 'error');
      }
    },
    [activeConvId, loadConversationMessages, onToast]
  );

  const sendMessage = useCallback(
    async ({ text, documentId = null, documentFilename = null }) => {
      const trimmed = (text || '').trim();
      if (!trimmed || isSendingRef.current) return false;

      isSendingRef.current = true;
      setLoading(true);

      let targetConvId = activeConversation?.id || null;
      const tempConvId = targetConvId || `temp-conv-${Date.now()}`;
      const tempUserMsgId = `temp-u-${Date.now()}`;

      const optimisticUserMsg = {
        id: tempUserMsgId,
        role: 'user',
        content: trimmed,
        timestamp: formatTimeNow(),
      };

      if (!targetConvId) {
        const autoTitle = trimmed.length > 36 ? `${trimmed.slice(0, 36)}...` : trimmed;
        setConversations((prev) => [
          {
            id: tempConvId,
            title: autoTitle,
            date: 'Today',
            documentId: documentId || null,
            messages: [optimisticUserMsg],
            messagesLoaded: true,
          },
          ...prev,
        ]);
        setActiveConvId(tempConvId);
      } else {
        setConversations((prev) =>
          prev.map((c) =>
            c.id === targetConvId
              ? {
                  ...c,
                  title:
                    c.title === 'New Conversation'
                      ? trimmed.length > 36
                        ? `${trimmed.slice(0, 36)}...`
                        : trimmed
                      : c.title,
                  date: 'Today',
                  messages: [...c.messages, optimisticUserMsg],
                  messagesLoaded: true,
                }
              : c
          )
        );
      }

      const startTime = performance.now();
      try {
        const data = await chatService.sendMessage({
          message: trimmed,
          conversationId: targetConvId,
          documentId: documentId || undefined,
        });

        const duration = data.duration || `${((performance.now() - startTime) / 1000).toFixed(1)}s`;
        const realConvId = data.conversation_id;

        const assistantMsg = {
          id: data.assistant_message_id || `msg-a-${Date.now()}`,
          role: 'assistant',
          content: data.response,
          sources: data.sources || [],
          documentId: documentId || null,
          documentFilename: documentFilename || null,
          liked: false,
          disliked: false,
          timestamp: formatTimeNow(),
          duration,
        };

        setConversations((prev) => {
          const updated = prev.map((c) => {
            if (c.id !== tempConvId && c.id !== realConvId) return c;
            const replacedMessages = c.messages.map((m) =>
              m.id === tempUserMsgId && data.user_message_id ? { ...m, id: data.user_message_id } : m
            );
            return {
              ...c,
              id: realConvId,
              title: data.title || c.title,
              date: 'Today',
              messages: [...replacedMessages, assistantMsg],
              messagesLoaded: true,
            };
          });
          // Move active conversation to top since updated_at changed
          const active = updated.find((c) => c.id === realConvId);
          const others = updated.filter((c) => c.id !== realConvId);
          return active ? [active, ...others] : updated;
        });

        setActiveConvId(realConvId);
        return true;
      } catch (err) {
        const duration = ((performance.now() - startTime) / 1000).toFixed(1);
        const rawDetail = err.response?.data?.detail;
        const formattedDetail =
          typeof rawDetail === 'string'
            ? rawDetail
            : rawDetail && typeof rawDetail === 'object' && rawDetail.message
              ? rawDetail.message
              : null;
        const detail =
          formattedDetail ||
          (err.code === 'ECONNABORTED'
            ? 'Request timed out while waiting for Gemini (Render cold start or busy model). Please retry.'
            : err.request && !err.response
              ? 'Backend server is unreachable or starting up (cold start takes ~30–45s). Please retry shortly.'
              : err.message || 'Unknown error occurred.');

        const errorMsg = {
          id: `msg-e-${Date.now()}`,
          role: 'assistant',
          content: `**Request Error:** ${detail}`,
          isError: true,
          sources: [],
          timestamp: formatTimeNow(),
          duration: `${duration}s`,
        };

        setConversations((prev) =>
          prev.map((c) =>
            c.id === tempConvId || c.id === targetConvId
              ? { ...c, messages: [...c.messages, errorMsg] }
              : c
          )
        );
        onToast?.(detail, 'error');
        return false;
      } finally {
        isSendingRef.current = false;
        setLoading(false);
      }
    },
    [activeConversation, onToast]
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
        const isPersistedConv = !String(convId).startsWith('temp-conv-');
        const data = await chatService.sendMessage({
          message: prevUserText,
          conversationId: isPersistedConv ? convId : null,
          documentId: targetDocId || undefined,
          regenerate: true,
          replaceMessageId: !String(msgId).startsWith('msg-e-') && !String(msgId).startsWith('msg-sys-') ? msgId : null,
        });

        const duration = data.duration || `${((performance.now() - startTime) / 1000).toFixed(1)}s`;
        setConversations((prev) =>
          prev.map((c) => {
            if (c.id !== convId) return c;
            return {
              ...c,
              id: data.conversation_id || c.id,
              messages: c.messages.map((m) =>
                m.id === msgId
                  ? {
                      ...m,
                      id: data.assistant_message_id || m.id,
                      content: data.response,
                      sources: data.sources || [],
                      documentId: targetDocId,
                      documentFilename: targetDocFilename,
                      isError: false,
                      timestamp: formatTimeNow(),
                      duration,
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
    [activeConversation, onToast]
  );

  const toggleFeedback = useCallback(
    async (msgId, type) => {
      if (!activeConversation) return;
      const convId = activeConversation.id;
      const target = activeConversation.messages.find((m) => m.id === msgId);
      if (!target) return;

      let nextFeedback = null;
      if (type === 'like') {
        nextFeedback = target.liked ? null : 'like';
      } else {
        nextFeedback = target.disliked ? null : 'dislike';
      }

      setConversations((prev) =>
        prev.map((c) => {
          if (c.id !== convId) return c;
          return {
            ...c,
            messages: c.messages.map((m) =>
              m.id === msgId
                ? { ...m, liked: nextFeedback === 'like', disliked: nextFeedback === 'dislike' }
                : m
            ),
          };
        })
      );

      if (!String(msgId).startsWith('msg-') && !String(msgId).startsWith('temp-')) {
        try {
          await chatService.updateMessageFeedback(msgId, nextFeedback);
        } catch (err) {
          console.warn('Feedback persistence warning:', err);
        }
      }
    },
    [activeConversation]
  );

  const deleteMessage = useCallback(
    async (msgId) => {
      if (!activeConversation) return;
      const convId = activeConversation.id;

      setConversations((prev) =>
        prev.map((c) =>
          c.id === convId ? { ...c, messages: c.messages.filter((m) => m.id !== msgId) } : c
        )
      );

      if (!String(msgId).startsWith('msg-') && !String(msgId).startsWith('temp-')) {
        try {
          await chatService.deleteMessage(msgId);
        } catch (err) {
          console.warn('Delete message warning:', err);
        }
      }
    },
    [activeConversation]
  );

  const addSystemNotice = useCallback(
    (filename, docId) => {
      if (!activeConversation) return;
      const convId = activeConversation.id;
      setConversations((prev) =>
        prev.map((c) =>
          c.id === convId
            ? {
                ...c,
                messages: [
                  ...c.messages,
                  {
                    id: `msg-sys-${Date.now()}`,
                    role: 'assistant',
                    content: `Document **${filename}** is indexed and ready. Ask any question or request a summary with page citations.`,
                    documentId: docId,
                    documentFilename: filename,
                    sources: ['Document'],
                    timestamp: formatTimeNow(),
                    duration: null,
                  },
                ],
              }
            : c
        )
      );
    },
    [activeConversation]
  );

  return {
    conversations,
    activeConvId,
    setActiveConvId: selectConversation,
    activeConversation,
    messages,
    loading,
    loadingConversations,
    loadingMessages,
    elapsedTimer,
    createNewChat,
    renameConversation,
    deleteConversation,
    sendMessage,
    regenerateResponse,
    toggleFeedback,
    deleteMessage,
    addSystemNotice,
    refreshConversations: fetchConversations,
  };
}
