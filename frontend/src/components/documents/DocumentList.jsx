import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { FileText, Image as ImageIcon, Pencil, Download, Trash2, RotateCw } from 'lucide-react';
import { Tooltip } from '../ui/Tooltip';
import { documentService } from '../../services/documentService';
import { isImageFilename } from '../../utils/formatters';

function ImageThumb({ doc }) {
  const [thumbUrl, setThumbUrl] = useState(doc.fileUrl || null);

  useEffect(() => {
    if (doc.fileUrl) {
      setThumbUrl(doc.fileUrl);
      return undefined;
    }
    const ref = doc.document_id || doc.filename;
    if (!ref) return undefined;

    let cancelled = false;
    let created = null;
    documentService
      .fetchDocumentBlobUrl(ref)
      .then((url) => {
        if (cancelled) {
          URL.revokeObjectURL(url);
          return;
        }
        created = url;
        setThumbUrl(url);
      })
      .catch(() => {});

    return () => {
      cancelled = true;
      if (created) URL.revokeObjectURL(created);
    };
  }, [doc.document_id, doc.filename, doc.fileUrl]);

  if (!thumbUrl) {
    return <ImageIcon size={14} className="nav-item-icon" />;
  }
  return <img src={thumbUrl} alt="" className="doc-thumb" />;
}

export function DocumentList({
  documents,
  activeDocument,
  collapsed,
  isProcessingFilename,
  onSelectDocument,
  onRenameDocument,
  onDownloadDocument,
  onRetryDocument,
  onRequestDeleteDocument,
  onRequestClearAll,
}) {
  const [editingDocId, setEditingDocId] = useState(null);
  const [editingName, setEditingName] = useState('');

  const startRename = (doc) => {
    setEditingDocId(doc.document_id || doc.filename);
    setEditingName(doc.filename);
  };

  const commitRename = async (doc) => {
    const trimmed = editingName.trim();
    setEditingDocId(null);
    if (!trimmed || trimmed === doc.filename) return;
    await onRenameDocument?.(doc.document_id || doc.filename, trimmed);
  };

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
              const docKey = doc.document_id || doc.filename;
              const isActive =
                activeDocument?.document_id
                  ? activeDocument.document_id === doc.document_id
                  : activeDocument?.filename === doc.filename;
              const isImage = doc.document_type === 'image' || isImageFilename(doc.filename);
              const normalizedStatus = String(doc.status || '').toLowerCase();
              const isProcessing =
                isProcessingFilename === doc.filename ||
                normalizedStatus === 'processing' ||
                normalizedStatus === 'queued' ||
                normalizedStatus === 'uploaded';
              const isFailed = normalizedStatus === 'failed' || normalizedStatus === 'missing file';
              const isUnindexed = normalizedStatus === 'unindexed' || !doc.document_id;
              const statusClass = isProcessing
                ? 'processing'
                : isFailed || isUnindexed
                  ? 'unindexed'
                  : 'ready';
              const statusLabel = isProcessing
                ? 'Processing & indexing...'
                : isFailed
                  ? doc.error_message || doc.processing_error || doc.status
                  : isUnindexed
                    ? 'Unindexed (re-upload to scope RAG)'
                    : 'Ready for AI Chat';

              const isEditing = editingDocId === docKey;

              const itemNode = (
                <motion.div
                  key={docKey}
                  layout
                  initial={{ opacity: 0, x: -8 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: -12, height: 0, marginBottom: 0 }}
                  transition={{ duration: 0.2 }}
                  className={`nav-item ${isActive ? 'active' : ''}`}
                  onClick={() => !isEditing && onSelectDocument(doc)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (!isEditing && (e.key === 'Enter' || e.key === ' ')) {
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
                    {isImage ? <ImageThumb doc={doc} /> : <FileText size={14} className="nav-item-icon" />}
                    {!collapsed && (
                      <div className="nav-item-meta">
                        {isEditing ? (
                          <input
                            type="text"
                            className="nav-item-rename-input"
                            value={editingName}
                            autoFocus
                            onClick={(e) => e.stopPropagation()}
                            onChange={(e) => setEditingName(e.target.value)}
                            onBlur={() => commitRename(doc)}
                            onKeyDown={(e) => {
                              e.stopPropagation();
                              if (e.key === 'Enter') commitRename(doc);
                              if (e.key === 'Escape') setEditingDocId(null);
                            }}
                          />
                        ) : (
                          <>
                            <span className="nav-item-title">{doc.filename}</span>
                            <span className="nav-item-sub">
                              {doc.upload_date}
                              {doc.total_pages && !isImage ? ` · ${doc.total_pages}p` : ''}
                              {isImage ? ' · Image' : ''}
                            </span>
                          </>
                        )}
                      </div>
                    )}
                  </div>

                  {!collapsed && !isEditing && (
                    <div className="nav-item-actions">
                      <span className={`status-dot ${statusClass}`} title={statusLabel} aria-label={statusLabel} />
                      {isFailed && onRetryDocument && (
                        <button
                          type="button"
                          className="nav-item-edit"
                          aria-label={`Retry ${doc.filename}`}
                          title="Retry processing"
                          onClick={(e) => {
                            e.stopPropagation();
                            onRetryDocument(doc);
                          }}
                        >
                          <RotateCw size={12} />
                        </button>
                      )}
                      {onRenameDocument && (
                        <button
                          type="button"
                          className="nav-item-edit"
                          aria-label={`Rename ${doc.filename}`}
                          title="Rename"
                          onClick={(e) => {
                            e.stopPropagation();
                            startRename(doc);
                          }}
                        >
                          <Pencil size={12} />
                        </button>
                      )}
                      {onDownloadDocument && (
                        <button
                          type="button"
                          className="nav-item-edit"
                          aria-label={`Download ${doc.filename}`}
                          title="Download original"
                          onClick={(e) => {
                            e.stopPropagation();
                            onDownloadDocument(doc.document_id || doc.filename, doc.filename);
                          }}
                        >
                          <Download size={12} />
                        </button>
                      )}
                      <button
                        type="button"
                        className="nav-item-delete"
                        aria-label={`Delete ${doc.filename}`}
                        title="Delete"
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
                  <Tooltip key={docKey} content={doc.filename} side="right">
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
