import React, { Suspense, useState, useEffect } from 'react';
import { FileText, Download, AlertCircle } from 'lucide-react';
import { ViewerToolbar } from './ViewerToolbar';
import { Skeleton } from '../ui/Skeleton';
import { documentService } from '../../services/documentService';
import { formatFileSize, isImageFilename, isPdfFilename, isWordFilename } from '../../utils/formatters';

const LazyPDFViewer = React.lazy(() => import('./PDFViewer'));

export function DocumentViewer({
  document,
  currentPage,
  totalPages,
  zoom,
  fitWidth,
  highlightPulse,
  isFullscreen,
  onPageChange,
  onTotalPagesChange,
  onZoomIn,
  onZoomOut,
  onFitWidth,
  onResetZoom,
  onMeasuredFitZoom,
  onToggleFullscreen,
  onClose,
}) {
  const [resolvedTotal, setResolvedTotal] = useState(totalPages || 0);
  const [fetchedBlobUrl, setFetchedBlobUrl] = useState(null);
  const [fetchingFile, setFetchingFile] = useState(false);
  const [fetchError, setFetchError] = useState(null);

  useEffect(() => {
    setResolvedTotal(document?.total_pages || totalPages || 0);
  }, [document, totalPages]);

  const docRef = document?.document_id || document?.filename || null;
  const directBlobUrl = document?.fileUrl || null;

  useEffect(() => {
    if (!document) {
      setFetchedBlobUrl(null);
      setFetchingFile(false);
      setFetchError(null);
      return undefined;
    }

    if (directBlobUrl) {
      setFetchedBlobUrl(directBlobUrl);
      setFetchingFile(false);
      setFetchError(null);
      return undefined;
    }

    let cancelled = false;
    let createdObjectUrl = null;
    setFetchingFile(true);
    setFetchError(null);
    setFetchedBlobUrl(null);

    documentService
      .fetchDocumentBlobUrl(docRef)
      .then((objectUrl) => {
        if (cancelled) {
          URL.revokeObjectURL(objectUrl);
          return;
        }
        createdObjectUrl = objectUrl;
        setFetchedBlobUrl(objectUrl);
        setFetchingFile(false);
      })
      .catch((err) => {
        if (cancelled) return;
        console.error('Authenticated document fetch failed:', err);
        setFetchError(err.response?.data?.detail || 'Unable to load protected document preview.');
        setFetchingFile(false);
      });

    return () => {
      cancelled = true;
      if (createdObjectUrl) {
        URL.revokeObjectURL(createdObjectUrl);
      }
    };
  }, [document, docRef, directBlobUrl]);

  const filename = document?.filename || '';
  const isPdf = isPdfFilename(filename);
  const isWord = isWordFilename(filename);
  const isImage = isImageFilename(filename);
  const fileUrl = fetchedBlobUrl;

  const handleTotalChange = (num) => {
    setResolvedTotal(num);
    onTotalPagesChange?.(num);
  };

  return (
    <div className={`viewer-shell ${isFullscreen ? 'fullscreen' : ''}`}>
      <ViewerToolbar
        filename={filename}
        isPdf={isPdf}
        isImage={isImage}
        currentPage={currentPage}
        totalPages={resolvedTotal}
        zoom={zoom}
        fitWidth={fitWidth}
        isFullscreen={isFullscreen}
        fileUrl={fileUrl}
        onPrevPage={() => onPageChange(Math.max(1, currentPage - 1))}
        onNextPage={() => onPageChange(resolvedTotal ? Math.min(resolvedTotal, currentPage + 1) : currentPage + 1)}
        onGoToPage={onPageChange}
        onZoomIn={onZoomIn}
        onZoomOut={onZoomOut}
        onFitWidth={onFitWidth}
        onResetZoom={onResetZoom}
        onToggleFullscreen={onToggleFullscreen}
        onClose={onClose}
      />

      {!document ? (
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: 32, textAlign: 'center', color: 'var(--text-muted)' }}>
          <FileText size={38} style={{ marginBottom: 12, opacity: 0.45 }} />
          <p style={{ fontSize: 14, color: 'var(--text-primary)', fontWeight: 500 }}>No document selected</p>
          <p style={{ fontSize: 12.5, marginTop: 6, maxWidth: 280 }}>
            Select a document from the sidebar or upload a new file to inspect it here.
          </p>
        </div>
      ) : fetchingFile ? (
        <div className="viewer-canvas-scroll">
          <div style={{ width: '100%', maxWidth: 460, display: 'flex', flexDirection: 'column', gap: 12 }}>
            <Skeleton height={24} width="50%" />
            <Skeleton height={500} borderRadius={8} />
          </div>
        </div>
      ) : fetchError ? (
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: 32, textAlign: 'center', color: 'var(--text-secondary)' }}>
          <AlertCircle size={32} color="var(--error)" style={{ marginBottom: 10 }} />
          <p style={{ fontSize: 14, color: 'var(--text-primary)', fontWeight: 500 }}>{fetchError}</p>
        </div>
      ) : isPdf ? (
        <Suspense
          fallback={
            <div className="viewer-canvas-scroll">
              <div style={{ width: '100%', maxWidth: 460, display: 'flex', flexDirection: 'column', gap: 12 }}>
                <Skeleton height={24} width="50%" />
                <Skeleton height={500} borderRadius={8} />
              </div>
            </div>
          }
        >
          <LazyPDFViewer
            fileUrl={fileUrl}
            currentPage={currentPage}
            zoom={zoom}
            fitWidth={fitWidth}
            highlightPulse={highlightPulse}
            onTotalPagesChange={handleTotalChange}
            onPageClamp={onPageChange}
            onMeasuredFitZoom={onMeasuredFitZoom}
          />
        </Suspense>
      ) : isImage ? (
        <div className="viewer-canvas-scroll" style={{ justifyContent: 'center' }}>
          <div className="image-viewer-frame">
            <img
              src={fileUrl}
              alt={filename}
              className="image-viewer-img"
              style={
                fitWidth
                  ? { maxWidth: '100%', maxHeight: '78dvh', width: 'auto', height: 'auto' }
                  : { width: `${zoom}%`, maxWidth: 'none', height: 'auto' }
              }
            />
          </div>
        </div>
      ) : isWord ? (
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: 32, textAlign: 'center' }}>
          <div style={{ width: 56, height: 56, borderRadius: 14, background: 'var(--accent-subtle)', border: '1px solid var(--accent-border)', color: 'var(--accent-primary)', display: 'flex', alignItems: 'center', justifyContent: 'center', marginBottom: 16 }}>
            <FileText size={26} />
          </div>
          <h3 style={{ fontSize: 15.5, fontWeight: 600, color: 'var(--text-primary)', marginBottom: 6 }}>{filename}</h3>
          <p style={{ fontSize: 13, color: 'var(--text-secondary)', maxWidth: 310, lineHeight: 1.55 }}>
            Word documents ({filename.split('.').pop().toUpperCase()}) are indexed for AI chat and
            semantic search, but inline canvas preview is only supported for PDF files.
          </p>
          <div style={{ marginTop: 14, padding: '8px 14px', background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)', borderRadius: 8, fontSize: 12, color: 'var(--text-secondary)' }}>
            Size: {formatFileSize(document.size)} · Uploaded: {document.upload_date || 'Recent'}
          </div>
          {fileUrl && (
            <a href={fileUrl} download={filename} className="btn btn-primary" style={{ marginTop: 18, textDecoration: 'none' }}>
              <Download size={14} />
              <span>Download Document</span>
            </a>
          )}
        </div>
      ) : (
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: 32, textAlign: 'center', color: 'var(--text-secondary)' }}>
          <AlertCircle size={32} style={{ marginBottom: 10 }} />
          <p>Preview unavailable for this file format.</p>
        </div>
      )}
    </div>
  );
}
