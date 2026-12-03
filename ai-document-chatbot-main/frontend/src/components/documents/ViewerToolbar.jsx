import React, { useState, useEffect } from 'react';
import {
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
      <div className="viewer-file-title">
        <FileText size={15} style={{ color: 'var(--accent-primary)', flexShrink: 0 }} />
        <span className="viewer-filename" title={filename}>
          {filename || 'Document Preview'}
        </span>
      </div>

      <div className="viewer-controls">
        {isPdf && (
          <>
            <Tooltip content="Previous page">
              <button
                type="button"
                className="icon-btn"
                style={{ width: 28, height: 28 }}
                onClick={onPrevPage}
                disabled={currentPage <= 1}
                aria-label="Previous page"
              >
                <ChevronLeft size={14} />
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
              <button
                type="button"
                className="icon-btn"
                style={{ width: 28, height: 28 }}
                onClick={onNextPage}
                disabled={totalPages ? currentPage >= totalPages : false}
                aria-label="Next page"
              >
                <ChevronRight size={14} />
              </button>
            </Tooltip>

            <div style={{ width: 1, height: 16, background: 'var(--border-subtle)', margin: '0 2px' }} />

            <Tooltip content="Zoom out">
              <button
                type="button"
                className="icon-btn"
                style={{ width: 28, height: 28 }}
                onClick={onZoomOut}
                disabled={zoom <= 50}
                aria-label="Zoom out"
              >
                <ZoomOut size={14} />
              </button>
            </Tooltip>

            <span style={{ fontSize: 11.5, fontFamily: 'var(--font-mono)', color: 'var(--text-secondary)', minWidth: 38, textAlign: 'center' }}>
              {Math.round(zoom)}%
            </span>

            <Tooltip content="Zoom in">
              <button
                type="button"
                className="icon-btn"
                style={{ width: 28, height: 28 }}
                onClick={onZoomIn}
                disabled={zoom >= 240}
                aria-label="Zoom in"
              >
                <ZoomIn size={14} />
              </button>
            </Tooltip>

            <Tooltip content="Fit width">
              <button
                type="button"
                className={`icon-btn ${fitWidth ? 'active' : ''}`}
                style={{ width: 28, height: 28 }}
                onClick={onFitWidth}
                aria-label="Fit to width"
              >
                <MoveHorizontal size={14} />
              </button>
            </Tooltip>

            <Tooltip content="Reset zoom (100%)">
              <button
                type="button"
                className="icon-btn"
                style={{ width: 28, height: 28 }}
                onClick={onResetZoom}
                aria-label="Reset zoom"
              >
                <RotateCcw size={13} />
              </button>
            </Tooltip>
          </>
        )}

        {fileUrl && (
          <>
            <Tooltip content="Download document">
              <a
                href={fileUrl}
                download={filename}
                className="icon-btn"
                style={{ width: 28, height: 28 }}
                aria-label="Download document"
              >
                <Download size={14} />
              </a>
            </Tooltip>

            {isPdf && (
              <Tooltip content="Open in new tab">
                <a
                  href={`${fileUrl}#page=${currentPage}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="icon-btn"
                  style={{ width: 28, height: 28 }}
                  aria-label="Open PDF in new tab"
                >
                  <ExternalLink size={14} />
                </a>
              </Tooltip>
            )}
          </>
        )}

        <Tooltip content={isFullscreen ? 'Exit fullscreen' : 'Fullscreen viewer'}>
          <button
            type="button"
            className="icon-btn"
            style={{ width: 28, height: 28 }}
            onClick={onToggleFullscreen}
            aria-label={isFullscreen ? 'Exit fullscreen' : 'Fullscreen viewer'}
          >
            {isFullscreen ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
          </button>
        </Tooltip>

        <Tooltip content="Close viewer">
          <button
            type="button"
            className="icon-btn"
            style={{ width: 28, height: 28 }}
            onClick={onClose}
            aria-label="Close document viewer"
          >
            <X size={15} />
          </button>
        </Tooltip>
      </div>
    </div>
  );
}
