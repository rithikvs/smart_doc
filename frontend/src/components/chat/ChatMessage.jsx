import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { AIOrb } from './AIOrb';
import { MarkdownRenderer } from './MarkdownRenderer';
import { MessageActions } from './MessageActions';
import { SourcesPanel } from '../documents/SourcesPanel';

export function ChatMessage({
  message,
  disabled,
  onCitationClick,
  onRegenerate,
  onLike,
  onDislike,
  onOpenViewer,
  onDeleteMessage,
  onToast,
}) {
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const isUser = message.role === 'user';

  const handleCopy = (text) => {
    navigator.clipboard.writeText(text);
    onToast?.('Response copied to clipboard.', 'success');
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
      className={`chat-message-row ${isUser ? 'user' : 'assistant'}`}
    >
      {!isUser && (
        <div className="assistant-desktop-orb" style={{ paddingTop: 2 }}>
          <AIOrb state="idle" size="sm" />
        </div>
      )}

      <div className="message-col">
        {isUser ? (
          <>
            <div className="user-bubble">{message.content}</div>
            {message.timestamp && (
              <span className="message-meta-info" style={{ marginTop: 4 }}>
                {message.timestamp}
              </span>
            )}
          </>
        ) : (
          <>
            <div className="assistant-mobile-header">
              <AIOrb state="idle" size="sm" />
              <span>SmartDoc AI</span>
            </div>

            <div className="assistant-body">
              <MarkdownRenderer
                content={message.content}
                onCitationClick={(pageNum) =>
                  onCitationClick?.(pageNum, message.documentFilename)
                }
              />
            </div>

            <MessageActions
              message={message}
              disabled={disabled}
              sourcesOpen={sourcesOpen}
              onCopy={handleCopy}
              onRegenerate={() => onRegenerate?.(message.id)}
              onLike={() => onLike?.(message.id)}
              onDislike={() => onDislike?.(message.id)}
              onToggleSources={() => setSourcesOpen((prev) => !prev)}
              onOpenViewer={onOpenViewer}
              onDeleteMessage={onDeleteMessage}
            />

            <SourcesPanel
              isOpen={sourcesOpen}
              sources={message.sources}
              documentFilename={message.documentFilename}
              onOpenDocument={onOpenViewer}
            />
          </>
        )}
      </div>
    </motion.div>
  );
}
