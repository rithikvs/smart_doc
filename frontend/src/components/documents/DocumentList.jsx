import React from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { FileText, Image as ImageIcon, Trash2 } from 'lucide-react';
import { Tooltip } from '../ui/Tooltip';
import { isImageFilename } from '../../utils/formatters';

export function DocumentList({
  documents,
  activeDocument,
  collapsed,
  isProcessingFilename,
  onSelectDocument,
  onRequestDeleteDocument,
  onRequestClearAll,
}) {
  return (
    <div>
      {!collapsed && (
        <div className="sidebar-section-header">
          <div className="sidebar-section-left">
            <span>Documents</span>
            <span className="sidebar-count">{documents.length}</span>
          </div>
          {documents.length > 0 && (
            <button
              type="button"
              className="btn-clear-docs"
              onClick={onRequestClearAll}
              title="Delete all uploaded documents"
              aria-label="Delete all uploaded documents"
            >
              <Trash2 size={11} />
              <span>Clear All</span>
            </button>
          )}
        </div>
      )}

      <div className="nav-list">
        {documents.length === 0 && !collapsed ? (
          <div className="sidebar-empty">No documents uploaded</div>
        ) : (
          <AnimatePresence initial={false}>
            {documents.map((doc) => {
              const isActive = activeDocument?.filename === doc.filename;
              const isProcessing = isProcessingFilename === doc.filename;
              const isUnindexed = doc.status === 'Unindexed' || !doc.document_id;
              const statusClass = isProcessing ? 'processing' : isUnindexed ? 'unindexed' : 'ready';
              const statusLabel = isProcessing
                ? 'Indexing...'
                : isUnindexed
                  ? 'Unindexed (re-upload to scope RAG)'
                  : 'Indexed & Ready';

              const itemNode = (
                <motion.div
                  key={doc.filename}
                  layout
                  initial={{ opacity: 0, x: -8 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: -12, height: 0, marginBottom: 0 }}
                  transition={{ duration: 0.2 }}
                  className={`nav-item ${isActive ? 'active' : ''}`}
                  onClick={() => onSelectDocument(doc)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onSelectDocument(doc);
                    }
                  }}
                  aria-label={`Open document ${doc.filename}`}
                >
                  {isActive ? (
                    <motion.div
                      layoutId="activeDocBg"
                      className="nav-item-bg"
                      transition={{ type: 'spring', stiffness: 320, damping: 30 }}
                    />
                  ) : (
                    <div className="nav-item-hover-bg" />
                  )}

                  {isActive && <div className="nav-item-active-bar" />}

                  <div className="nav-item-content" style={collapsed ? { justifyContent: 'center' } : undefined}>
                    {isImageFilename(doc.filename) ? (
                      <ImageIcon size={14} className="nav-item-icon" />
                    ) : (
                      <FileText size={14} className="nav-item-icon" />
                    )}
                    {!collapsed && (
                      <div className="nav-item-meta">
                        <span className="nav-item-title">{doc.filename}</span>
                        <span className="nav-item-sub">
                          {doc.upload_date}
                          {doc.total_pages ? ` · ${doc.total_pages}p` : ''}
                        </span>
                      </div>
                    )}
                  </div>

                  {!collapsed && (
                    <div className="nav-item-actions">
                      <span className={`status-dot ${statusClass}`} title={statusLabel} aria-label={statusLabel} />
                      <button
                        type="button"
                        className="nav-item-delete"
                        aria-label={`Delete ${doc.filename}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          onRequestDeleteDocument(doc.filename);
                        }}
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  )}
                </motion.div>
              );

              if (collapsed) {
                return (
                  <Tooltip key={doc.filename} content={doc.filename} side="right">
                    {itemNode}
                  </Tooltip>
                );
              }
              return itemNode;
            })}
          </AnimatePresence>
        )}
      </div>
    </div>
  );
}
