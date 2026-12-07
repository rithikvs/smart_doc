import React, { useRef, useEffect } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Paperclip, Send, X, FileText, Image as ImageIcon, AlertTriangle, Loader2 } from 'lucide-react';
import { Tooltip } from '../ui/Tooltip';
import { isImageFilename } from '../../utils/formatters';

export function ChatComposer({
  value,
  onChange,
  onSend,
  onAttachClick,
  activeDocument,
  onClearDocumentScope,
  loading,
  uploading,
}) {
  const textareaRef = useRef(null);

  useEffect(() => {
    if (!textareaRef.current) return;
    textareaRef.current.style.height = 'auto';
    textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 160)}px`;
  }, [value]);

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (!loading && value.trim()) {
        onSend?.();
      }
    }
  };

  const isUnindexed = Boolean(activeDocument && !activeDocument.document_id);
  const isImage = activeDocument?.document_type === 'image' || isImageFilename(activeDocument?.filename || '');

  return (
    <motion.div
      className="composer-area"
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: 0.28, duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
    >
      <div className="composer-shell">
        <AnimatePresence>
          {activeDocument && (
            <motion.div
              className="composer-chip-row"
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.18 }}
            >
              <div
                className={`composer-doc-chip ${isUnindexed ? 'warning' : ''}`}
                title={
                  isUnindexed
                    ? 'This file is not indexed in Firestore. Re-upload to enable document-scoped retrieval.'
                    : `Scoped to ${activeDocument.filename}`
                }
              >
                {isUnindexed ? <AlertTriangle size={12} /> : isImage ? <ImageIcon size={12} /> : <FileText size={12} />}
                <span className="composer-doc-chip-name">
                  {isUnindexed
                    ? `${activeDocument.filename} (Unindexed)`
                    : `Scoped: ${activeDocument.filename}`}
                </span>
                <button
                  type="button"
                  onClick={onClearDocumentScope}
                  aria-label="Clear active document scope"
                  style={{
                    background: 'transparent',
                    border: 'none',
                    color: 'inherit',
                    cursor: 'pointer',
                    display: 'inline-flex',
                    padding: 0,
                  }}
                >
                  <X size={12} />
                </button>
              </div>
              <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                {isUnindexed ? 'Re-upload to index' : 'Document-scoped RAG'}
              </span>
            </motion.div>
          )}
        </AnimatePresence>

        <div className="composer-input-row">
          <Tooltip content="Upload PDF, DOCX, TXT, CSV, or image (JPG, PNG, WEBP)">
            <button
              type="button"
              className="icon-btn"
              onClick={onAttachClick}
              disabled={uploading || loading}
              aria-label="Attach document"
            >
              {uploading ? (
                <Loader2
                  size={16}
                  style={{ animation: 'orbRotateSlow 1s linear infinite', color: 'var(--accent-primary)' }}
                />
              ) : (
                <Paperclip size={16} />
              )}
            </button>
          </Tooltip>

          <textarea
            ref={textareaRef}
            className="composer-textarea"
            rows={1}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={loading}
            aria-label="Message Aazhi AI"
            placeholder={
              activeDocument
                ? `Ask anything about ${activeDocument.filename}...`
                : 'Ask a question or drop a document anywhere...'
            }
          />

          <AnimatePresence>
            {value.length > 0 && !loading && (
              <motion.div
                initial={{ opacity: 0, scale: 0.85 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.85 }}
                transition={{ duration: 0.14 }}
              >
                <Tooltip content="Clear input">
                  <button
                    type="button"
                    className="icon-btn"
                    onClick={() => onChange('')}
                    aria-label="Clear message input"
                  >
                    <X size={14} />
                  </button>
                </Tooltip>
              </motion.div>
            )}
          </AnimatePresence>

          <Tooltip content="Send message (Enter)">
            <motion.button
              type="button"
              whileTap={!loading && value.trim() ? { scale: 0.9 } : undefined}
              className="composer-send-btn"
              onClick={onSend}
              disabled={loading || !value.trim()}
              aria-label="Send message"
            >
              {loading ? (
                <Loader2 size={15} style={{ animation: 'orbRotateSlow 1s linear infinite' }} />
              ) : (
                <Send size={15} />
              )}
            </motion.button>
          </Tooltip>
        </div>
      </div>

      <div className="composer-footer">
        <span>Enter to send · Shift + Enter for new line</span>
        <span>Press Ctrl+K / ⌘K for command palette</span>
      </div>
    </motion.div>
  );
}
