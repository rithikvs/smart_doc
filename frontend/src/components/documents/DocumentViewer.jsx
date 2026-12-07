import React, { Suspense, useState, useEffect } from 'react';
import { FileText, AlertCircle } from 'lucide-react';
import { ViewerToolbar } from './ViewerToolbar';
import { Skeleton } from '../ui/Skeleton';
import { documentService } from '../../services/documentService';
import { isImageFilename, isPdfFilename, isTextFilename, isWordFilename } from '../../utils/formatters';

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
  onDownloadDocument,
  onRenameDocument,
  onDeleteDocument,
  onClose,
}) {
  const [resolvedTotal, setResolvedTotal] = useState(totalPages || 0);
  const [fetchedBlobUrl, setFetchedBlobUrl] = useState(null);
  const [fetchedText, setFetchedText] = useState(null);
  const [fetchingFile, setFetchingFile] = useState(false);
  const [fetchError, setFetchError] = useState(null);

  useEffect(() => {
    setResolvedTotal(document?.total_pages || totalPages || 0);
  }, [document, totalPages]);

  const docRef = document?.document_id || document?.filename || null;
  const directBlobUrl = document?.fileUrl || null;

  const filename = document?.filename || '';
  const isPdf = document?.document_type === 'pdf' || isPdfFilename(filename);
  const isImage = document?.document_type === 'image' || isImageFilename(filename);
  const isTxt = document?.document_type === 'txt' || isTextFilename(filename);
  const isDocx = document?.document_type === 'docx' || isWordFilename(filename);

  useEffect(() => {
    if (!document) {
      setFetchedBlobUrl(null);
      setFetchedText(null);
      setFetchingFile(false);
      setFetchError(null);
      return undefined;
    }

    if (isTxt) {
      let cancelled = false;
      setFetchingFile(true);
      setFetchError(null);
      setFetchedBlobUrl(null);
      setFetchedText(null);
      documentService
        .fetchDocumentText(docRef)
        .then((txt) => {
          if (cancelled) return;
          setFetchedText(txt);
          setFetchingFile(false);
        })
        .catch((err) => {
          if (cancelled) return;
          setFetchError(err.response?.data?.detail || 'Unable to load text preview.');
          setFetchingFile(false);
        });
      return () => {
        cancelled = true;
      };
    }

    if (isDocx) {
      setFetchedBlobUrl(null);
      setFetchedText(null);
      setFetchingFile(false);
      setFetchError(null);
      return undefined;
    }

    if (directBlobUrl) {
      setFetchedBlobUrl(directBlobUrl);
      setFetchedText(null);
      setFetchingFile(false);
      setFetchError(null);
      return undefined;
    }

    let cancelled = false;
    let createdObjectUrl = null;
    setFetchingFile(true);
    setFetchError(null);
    setFetchedBlobUrl(null);
    setFetchedText(null);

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
  }, [document, docRef, directBlobUrl, isTxt, isDocx]);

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
        onDownload={document ? () => onDownloadDocument?.(docRef, filename) : undefined}
        onRename={
          document && onRenameDocument
            ? () => {
                const next = window.prompt('Rename document:', filename);
                if (next && next.trim() && next.trim() !== filename) {
                  onRenameDocument(docRef, next.trim());
                }
              }
            : undefined
        }
        onDelete={document ? () => onDeleteDocument?.(filename) : undefined}
        onClose={onClose}
      />

      {!document ? (
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: 32, textAlign: 'center', color: 'var(--text-muted)' }}>
          <FileText size={38} style={{ marginBottom: 12, opacity: 0.45 }} />
          <p style={{ fontSize: 14, color: 'var(--text-primary)', fontWeight: 500 }}>No document selected</p>
          <p style={{ fontSize: 12.5, marginTop: 6, maxWidth: 280 }}>
            Select a PDF or image from the sidebar, or upload new files to inspect them here.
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
      ) : isImage && fileUrl ? (
        <div className="viewer-canvas-scroll viewer-image-stage">
          <img
            src={fileUrl}
            alt={filename}
            className="viewer-full-image"
            style={
              fitWidth
                ? { maxWidth: '100%', height: 'auto' }
                : { width: `${zoom}%`, maxWidth: 'none', height: 'auto' }
            }
          />
        </div>
      ) : isTxt && fetchedText !== null ? (
        <div className="viewer-canvas-scroll" style={{ alignItems: 'flex-start' }}>
          <pre
            style={{
              width: '100%',
              margin: 0,
              padding: 18,
              whiteSpace: 'pre-wrap',
              wordBreak: 'break-word',
              fontFamily: 'var(--font-mono)',
              fontSize: 12.5,
              lineHeight: 1.6,
              color: 'var(--text-primary)',
              background: 'var(--bg-elevated)',
              borderRadius: 8,
              border: '1px solid var(--border-subtle)',
            }}
          >
            {fetchedText}
          </pre>
        </div>
      ) : isDocx ? (
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: 32, textAlign: 'center', color: 'var(--text-secondary)', gap: 10 }}>
          <FileText size={36} style={{ opacity: 0.7, color: 'var(--accent-primary)' }} />
          <p style={{ fontSize: 14.5, color: 'var(--text-primary)', fontWeight: 600 }}>{filename}</p>
          {document.summary && (
            <p style={{ fontSize: 13, maxWidth: 420, lineHeight: 1.5 }}>{document.summary}</p>
          )}
          <p style={{ fontSize: 12.5, color: 'var(--text-muted)' }}>
            Word document indexed in Firestore for AI Q&amp;A. Click Download above to open the original DOCX.
          </p>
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
