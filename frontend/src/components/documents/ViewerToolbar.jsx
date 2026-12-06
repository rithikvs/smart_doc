import React, { useState, useEffect } from 'react';
import {
  ArrowLeft,
  FileText,
  Image as ImageIcon,
  ChevronLeft,
  ChevronRight,
  ZoomIn,
  ZoomOut,
  Maximize2,
  Minimize2,
  RotateCcw,
  Download,
  ExternalLink,
  Pencil,
  Trash2,
  X,
  MoveHorizontal,
} from 'lucide-react';
import { Tooltip } from '../ui/Tooltip';

export function ViewerToolbar({
  filename,
  isPdf,
  isImage,
  currentPage,
  totalPages,
  zoom,
  fitWidth,
  isFullscreen,
  fileUrl,
  onPrevPage,
  onNextPage,
  onGoToPage,
  onZoomIn,
  onZoomOut,
  onFitWidth,
  onResetZoom,
  onToggleFullscreen,
  onDownload,
  onRename,
  onDelete,
  onClose,
}) {
  const [pageInput, setPageInput] = useState(String(currentPage));

  useEffect(() => {
    setPageInput(String(currentPage));
  }, [currentPage]);

  const commitPage = () => {
    const parsed = parseInt(pageInput, 10);
    if (!Number.isNaN(parsed) && parsed >= 1) {
      const clamped = totalPages ? Math.min(parsed, totalPages) : parsed;
      onGoToPage?.(clamped);
      setPageInput(String(clamped));
    } else {
      setPageInput(String(currentPage));
    }
  };

  const canZoom = isPdf || isImage;

  return (
    <div className="viewer-toolbar">
      <div className="viewer-toolbar-top">
        <button
          type="button"
          className="btn btn-secondary viewer-back-btn"
          onClick={onClose}
          aria-label="Back to Chat"
        >
          <ArrowLeft size={15} />
          <span>Back to Chat</span>
        </button>

        <div className="viewer-file-title">
          {isImage ? (
            <ImageIcon size={15} style={{ color: 'var(--accent-primary)', flexShrink: 0 }} />
          ) : (
            <FileText size={15} style={{ color: 'var(--accent-primary)', flexShrink: 0 }} />
          )}
          <span className="viewer-filename" title={filename}>
            {filename || 'Document Preview'}
          </span>
        </div>

        <div className="viewer-mobile-quick-actions">
          {onDownload && filename && (
            <button
              type="button"
              className="icon-btn"
              onClick={onDownload}
              aria-label="Download original"
              title="Download original"
            >
              <Download size={15} />
            </button>
          )}
          {fileUrl && isPdf && (
            <a
              href={`${fileUrl}#page=${currentPage}`}
              target="_blank"
              rel="noopener noreferrer"
              className="icon-btn"
              aria-label="Open PDF in new tab"
            >
              <ExternalLink size={15} />
            </a>
          )}
        </div>
      </div>

      <div className="viewer-controls">
        {isPdf && (
          <>
            <Tooltip content="Previous page">
              <button type="button" className="icon-btn viewer-ctrl-btn" onClick={onPrevPage} disabled={currentPage <= 1} aria-label="Previous page">
                <ChevronLeft size={15} />
              </button>
            </Tooltip>

            <div style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
              <input
                type="text"
                inputMode="numeric"
                className="viewer-page-input"
                value={pageInput}
                onChange={(e) => setPageInput(e.target.value.replace(/[^0-9]/g, ''))}
                onBlur={commitPage}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    commitPage();
                    e.target.blur();
                  }
                }}
                aria-label="Page number"
              />
              <span className="viewer-page-total">/ {totalPages || '—'}</span>
            </div>

            <Tooltip content="Next page">
              <button type="button" className="icon-btn viewer-ctrl-btn" onClick={onNextPage} disabled={totalPages ? currentPage >= totalPages : false} aria-label="Next page">
                <ChevronRight size={15} />
              </button>
            </Tooltip>

            <div className="viewer-ctrl-divider" />
          </>
        )}

        {canZoom && (
          <>
            <Tooltip content="Zoom out">
              <button type="button" className="icon-btn viewer-ctrl-btn" onClick={onZoomOut} disabled={zoom <= 50} aria-label="Zoom out">
                <ZoomOut size={15} />
              </button>
            </Tooltip>

            <span className="viewer-zoom-readout">
              {Math.round(zoom)}%
            </span>

            <Tooltip content="Zoom in">
              <button type="button" className="icon-btn viewer-ctrl-btn" onClick={onZoomIn} disabled={zoom >= 240} aria-label="Zoom in">
                <ZoomIn size={15} />
              </button>
            </Tooltip>

            <Tooltip content="Fit width">
              <button type="button" className={`icon-btn viewer-ctrl-btn ${fitWidth ? 'active' : ''}`} onClick={onFitWidth} aria-label="Fit to width">
                <MoveHorizontal size={15} />
              </button>
            </Tooltip>

            <Tooltip content="Reset zoom (100%)">
              <button type="button" className="icon-btn viewer-ctrl-btn viewer-desktop-only" onClick={onResetZoom} aria-label="Reset zoom">
                <RotateCcw size={13} />
              </button>
            </Tooltip>
          </>
        )}

        {onRename && filename && (
          <Tooltip content="Rename file">
            <button type="button" className="icon-btn viewer-ctrl-btn" onClick={onRename} aria-label="Rename file">
              <Pencil size={13} />
            </button>
          </Tooltip>
        )}

        {onDownload && filename && (
          <Tooltip content="Download original">
            <button type="button" className="icon-btn viewer-ctrl-btn viewer-desktop-only" onClick={onDownload} aria-label="Download original">
              <Download size={14} />
            </button>
          </Tooltip>
        )}

        {fileUrl && isPdf && (
          <Tooltip content="Open in new tab">
            <a href={`${fileUrl}#page=${currentPage}`} target="_blank" rel="noopener noreferrer" className="icon-btn viewer-ctrl-btn viewer-desktop-only" aria-label="Open PDF in new tab">
              <ExternalLink size={14} />
            </a>
          </Tooltip>
        )}

        {onDelete && filename && (
          <Tooltip content="Delete file">
            <button type="button" className="icon-btn viewer-ctrl-btn" onClick={onDelete} aria-label="Delete file">
              <Trash2 size={13} />
            </button>
          </Tooltip>
        )}

        <Tooltip content={isFullscreen ? 'Exit fullscreen' : 'Fullscreen viewer'}>
          <button type="button" className="icon-btn viewer-ctrl-btn viewer-desktop-only" onClick={onToggleFullscreen} aria-label={isFullscreen ? 'Exit fullscreen' : 'Fullscreen viewer'}>
            {isFullscreen ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
          </button>
        </Tooltip>

        <Tooltip content="Close viewer">
          <button type="button" className="icon-btn viewer-ctrl-btn viewer-desktop-only" onClick={onClose} aria-label="Close document viewer">
            <X size={15} />
          </button>
        </Tooltip>
      </div>
    </div>
  );
}
