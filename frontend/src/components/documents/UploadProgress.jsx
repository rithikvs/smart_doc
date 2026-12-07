import React from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { FileText, CheckCircle2, AlertCircle, Loader2, X, RotateCw } from 'lucide-react';
import { formatFileSize } from '../../utils/formatters';

export function UploadProgress({ uploadState, onCancel, onRetry, onOpenPreview, onDismiss }) {
  const { active, filename, size, progress, phase, errorMessage, queueIndex, queueTotal, canRetry } = uploadState;

  return (
    <AnimatePresence>
      {active && (
        <motion.div
          className="upload-floating-card"
          initial={{ opacity: 0, y: 18, scale: 0.96 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 12, scale: 0.96 }}
          transition={{ type: 'spring', stiffness: 320, damping: 28 }}
          role="status"
          aria-live="polite"
        >
          <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
              <div
                style={{
                  width: 34,
                  height: 34,
                  borderRadius: 8,
                  background:
                    phase === 'success'
                      ? 'var(--success-bg)'
                      : phase === 'error'
                        ? 'var(--error-bg)'
                        : 'var(--accent-subtle)',
                  color:
                    phase === 'success'
                      ? 'var(--success)'
                      : phase === 'error'
                        ? 'var(--error)'
                        : 'var(--accent-primary)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  flexShrink: 0,
                }}
              >
                {phase === 'success' ? (
                  <CheckCircle2 size={18} />
                ) : phase === 'error' ? (
                  <AlertCircle size={18} />
                ) : (
                  <FileText size={17} />
                )}
              </div>

              <div style={{ minWidth: 0 }}>
                <div
                  style={{
                    fontSize: 13,
                    fontWeight: 500,
                    color: 'var(--text-primary)',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                    whiteSpace: 'nowrap',
                  }}
                  title={filename}
                >
                  {queueTotal > 1 ? `[${queueIndex}/${queueTotal}] ` : ''}
                  {filename}
                </div>
                <div style={{ fontSize: 11.5, color: 'var(--text-secondary)', marginTop: 2 }}>
                  {formatFileSize(size)} ·{' '}
                  {phase === 'uploading' && `Uploading (${progress}%)`}
                  {phase === 'uploaded' && 'Uploaded to Neon storage...'}
                  {phase === 'processing' && 'Processing & indexing for AI chat...'}
                  {phase === 'success' && (
                    <span style={{ color: 'var(--success)', fontWeight: 500 }}>Ready for AI Chat</span>
                  )}
                  {phase === 'error' && (
                    <span style={{ color: 'var(--error)' }}>Failed: {errorMessage || 'Upload error'}</span>
                  )}
                </div>
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: 4, flexShrink: 0 }}>
              {phase === 'success' && onOpenPreview && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ height: 24, padding: '0 8px', fontSize: 11 }}
                  onClick={onOpenPreview}
                >
                  Preview
                </button>
              )}
              {phase === 'uploading' && onCancel && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ height: 24, padding: '0 8px', fontSize: 11 }}
                  onClick={onCancel}
                >
                  Cancel
                </button>
              )}
              {phase === 'error' && canRetry && onRetry && (
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ height: 24, padding: '0 8px', fontSize: 11, gap: 4 }}
                  onClick={onRetry}
                >
                  <RotateCw size={11} />
                  <span>Retry</span>
                </button>
              )}
              <button
                type="button"
                className="icon-btn"
                style={{ width: 24, height: 24 }}
                onClick={onDismiss}
                aria-label="Close upload progress"
              >
                <X size={13} />
              </button>
            </div>
          </div>

          {(phase === 'uploading' || phase === 'uploaded' || phase === 'processing') && (
            <div className="upload-progress-track">
              {phase === 'uploading' ? (
                <div className="upload-progress-fill" style={{ width: `${progress}%` }} />
              ) : (
                <div className="upload-progress-indeterminate" />
              )}
            </div>
          )}

          {(phase === 'uploaded' || phase === 'processing') && (
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 8, fontSize: 11.5, color: 'var(--text-muted)' }}>
              <Loader2 size={12} style={{ animation: 'orbRotateSlow 1s linear infinite' }} />
              <span>
                {phase === 'uploaded'
                  ? 'Verifying cloud object & orientation...'
                  : 'Extracting text/OCR & saving vector index...'}
              </span>
            </div>
          )}
        </motion.div>
      )}
    </AnimatePresence>
  );
}
