import React, { useState, useEffect } from 'react';
import {
  ArrowLeft,
  FileText,
  ChevronLeft,
  ChevronRight,
  ZoomIn,
  ZoomOut,
  Maximize2,
  Minimize2,
  RotateCcw,
  Download,
  ExternalLink,
  X,
  MoveHorizontal,
} from 'lucide-react';
import { Tooltip } from '../ui/Tooltip';

export function ViewerToolbar({
  filename,
  isPdf,
  isImage = false,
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

  return (
    <div className="viewer-toolbar">
      {/* Top / Primary Bar: Mobile Back-to-Chat + Filename + Quick Actions */}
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
          <FileText size={15} style={{ color: 'var(--accent-primary)', flexShrink: 0 }} />
          <span className="viewer-filename" title={filename}>
            {filename || 'Document Preview'}
          </span>
        </div>

        <div className="viewer-mobile-quick-actions">
          {fileUrl && (
            <a
              href={fileUrl}
              download={filename}
              className="icon-btn"
              aria-label="Download document"
            >
              <Download size={15} />
            </a>
          )}
          {fileUrl && (isPdf || isImage) && (
            <a
              href={isPdf ? `${fileUrl}#page=${currentPage}` : fileUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="icon-btn"
              aria-label="Open file in new tab"
            >
              <ExternalLink size={15} />
            </a>
          )}
        </div>
      </div>

      {/* Controls Bar: Page Navigation, Zoom & Desktop Close */}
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

        {(isPdf || isImage) && (
          <>
            <Tooltip content="Zoom out">
              <button type="button" className="icon-btn viewer-ctrl-btn" onClick={onZoomOut} disabled={zoom <= 50} aria-label="Zoom out">
                <ZoomOut size={15} />
              </button>
            </Tooltip>

            <span className="viewer-zoom-readout">
              {fitWidth && isImage ? 'Fit' : `${Math.round(zoom)}%`}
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

        {fileUrl && (
          <>
            <Tooltip content="Download file">
              <a href={fileUrl} download={filename} className="icon-btn viewer-ctrl-btn viewer-desktop-only" aria-label="Download file">
                <Download size={14} />
              </a>
            </Tooltip>

            {(isPdf || isImage) && (
              <Tooltip content="Open in new tab">
                <a href={isPdf ? `${fileUrl}#page=${currentPage}` : fileUrl} target="_blank" rel="noopener noreferrer" className="icon-btn viewer-ctrl-btn viewer-desktop-only" aria-label="Open file in new tab">
                  <ExternalLink size={14} />
                </a>
              </Tooltip>
            )}
          </>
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
