import React from 'react';
import { motion } from 'framer-motion';
import { Plus, Upload } from 'lucide-react';
import { WelcomeScreen } from './WelcomeScreen';
import { MessageList } from './MessageList';
import { ChatComposer } from './ChatComposer';

export function ChatWorkspace({
  messages,
  loading,
  elapsedTimer,
  uploading,
  uploadPhase,
  activeDocument,
  inputMessage,
  onInputChange,
  onSendMessage,
  onAttachClick,
  onNewChat,
  onClearDocumentScope,
  onCitationClick,
  onRegenerate,
  onLike,
  onDislike,
  onOpenViewer,
  onDeleteMessage,
  onToast,
}) {
  const orbState = loading
    ? 'generating'
    : uploadPhase === 'uploading'
      ? 'uploading'
      : uploadPhase === 'processing' || uploadPhase === 'uploaded'
        ? 'processing'
        : 'idle';

  return (
    <motion.div
      style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0, overflow: 'hidden' }}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.36, delay: 0.08, ease: [0.22, 1, 0.36, 1] }}
    >
      {messages.length > 0 && (
        <div className="mobile-quick-bar" aria-label="Quick actions">
          <button
            type="button"
            className="btn btn-primary mobile-quick-btn"
            onClick={onAttachClick}
          >
            <Upload size={14} />
            <span>Upload File</span>
          </button>
          <button
            type="button"
            className="btn btn-secondary mobile-quick-btn"
            onClick={onNewChat}
          >
            <Plus size={14} />
            <span>New Chat</span>
          </button>
        </div>
      )}

      {messages.length === 0 ? (
        <WelcomeScreen
          orbState={orbState}
          activeDocument={activeDocument}
          onNewChat={onNewChat}
          onUploadClick={onAttachClick}
          onSelectSuggestion={(prompt) => {
            onInputChange(prompt);
          }}
        />
      ) : (
        <MessageList
          messages={messages}
          loading={loading}
          elapsedTimer={elapsedTimer}
          onCitationClick={onCitationClick}
          onRegenerate={onRegenerate}
          onLike={onLike}
          onDislike={onDislike}
          onOpenViewer={onOpenViewer}
          onDeleteMessage={onDeleteMessage}
          onToast={onToast}
        />
      )}

      <ChatComposer
        value={inputMessage}
        onChange={onInputChange}
        onSend={onSendMessage}
        onAttachClick={onAttachClick}
        activeDocument={activeDocument}
        onClearDocumentScope={onClearDocumentScope}
        loading={loading}
        uploading={uploading}
      />
    </motion.div>
  );
}
