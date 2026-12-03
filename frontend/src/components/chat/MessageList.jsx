import React, { useEffect, useRef } from 'react';
import { AnimatePresence } from 'framer-motion';
import { ChatMessage } from './ChatMessage';
import { ThinkingIndicator } from './ThinkingIndicator';

export function MessageList({
  messages,
  loading,
  elapsedTimer,
  onCitationClick,
  onRegenerate,
  onLike,
  onDislike,
  onOpenViewer,
  onDeleteMessage,
  onToast,
}) {
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages.length, loading]);

  // Keep latest message visible above mobile keyboard when viewport resizes
  useEffect(() => {
    const vv = window.visualViewport;
    if (!vv) return undefined;
    const handleViewportResize = () => {
      if (document.activeElement?.tagName === 'TEXTAREA') {
        endRef.current?.scrollIntoView({ behavior: 'auto', block: 'end' });
      }
    };
    vv.addEventListener('resize', handleViewportResize);
    return () => vv.removeEventListener('resize', handleViewportResize);
  }, []);

  return (
    <div className="chat-scroll-area">
      <div className="chat-container">
        {messages.map((msg) => (
          <ChatMessage
            key={msg.id}
            message={msg}
            disabled={loading}
            onCitationClick={onCitationClick}
            onRegenerate={onRegenerate}
            onLike={onLike}
            onDislike={onDislike}
            onOpenViewer={onOpenViewer}
            onDeleteMessage={onDeleteMessage}
            onToast={onToast}
          />
        ))}

        <AnimatePresence>
          {loading && <ThinkingIndicator elapsedTimer={elapsedTimer} />}
        </AnimatePresence>

        <div ref={endRef} style={{ height: 4 }} />
      </div>
    </div>
  );
}
