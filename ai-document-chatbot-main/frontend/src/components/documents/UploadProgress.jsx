import React from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  FileText,
  CheckCircle2,
  AlertCircle,
  Loader2,
  X,
} from 'lucide-react';
import { formatFileSize } from '../../utils/formatters';

export function UploadProgress({ uploadState, onDismiss }) {
  const { active, filename, size, progress, phase, errorMessage } = uploadState;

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
                  <motion.span
                    initial={{ scale: 0.5, opacity: 0 }}
                    animate={{ scale: 1, opacity: 1 }}
                    transition={{ type: 'spring', stiffness: 400, damping: 20 }}
                    style={{ display: 'inline-flex' }}
                  >
                    <CheckCircle2 size={18} />
                  </motion.span>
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
                  {filename}
                </div>
                <div style={{ fontSize: 11.5, color: 'var(--text-secondary)', marginTop: 2 }}>
                  {formatFileSize(size)} ·{' '}
                  {phase === 'uploading' && `Uploading (${progress}%)`}
                  {phase === 'processing' && 'Processing & indexing document...'}
                  {phase === 'success' && (
                    <span style={{ color: 'var(--success)', fontWeight: 500 }}>
                      Document ready.
                    </span>
                  )}
                  {phase === 'error' && (
                    <span style={{ color: 'var(--error)' }}>{errorMessage || 'Upload failed'}</span>
                  )}
                </div>
              </div>
            </div>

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

          {(phase === 'uploading' || phase === 'processing') && (
            <div className="upload-progress-track">
              {phase === 'uploading' ? (
                <div className="upload-progress-fill" style={{ width: `${progress}%` }} />
              ) : (
                <div className="upload-progress-indeterminate" />
              )}
            </div>
          )}

          {phase === 'processing' && (
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 6,
                marginTop: 8,
                fontSize: 11.5,
                color: 'var(--text-muted)',
              }}
            >
              <Loader2 size={12} style={{ animation: 'orbRotateSlow 1s linear infinite' }} />
              <span>Extracting text & building vector embeddings...</span>
            </div>
          )}
        </motion.div>
      )}
    </AnimatePresence>
  );
}
