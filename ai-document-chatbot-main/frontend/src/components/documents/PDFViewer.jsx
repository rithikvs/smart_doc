import React, { useEffect, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import * as pdfjsLib from 'pdfjs-dist';
import { AlertCircle, ExternalLink } from 'lucide-react';
import { Skeleton } from '../ui/Skeleton';

// Serve worker locally from public/pdf.worker.min.js
pdfjsLib.GlobalWorkerOptions.workerSrc = `${process.env.PUBLIC_URL || ''}/pdf.worker.min.js`;

export default function PDFViewer({
  fileUrl,
  currentPage,
  zoom,
  fitWidth,
  highlightPulse,
  onTotalPagesChange,
  onPageClamp,
  onMeasuredFitZoom,
}) {
  const containerRef = useRef(null);
  const canvasRef = useRef(null);
  const pdfDocRef = useRef(null);
  const renderTaskRef = useRef(null);

  const [docLoading, setDocLoading] = useState(true);
  const [pageRendering, setPageRendering] = useState(false);
  const [error, setError] = useState(null);
  const [containerWidth, setContainerWidth] = useState(440);
  const [docVersion, setDocVersion] = useState(0);

  // Measure container width for Fit-Width mode
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const observer = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.contentRect.width > 0) {
          setContainerWidth(entry.contentRect.width);
        }
      }
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // Load PDF document when fileUrl changes
  useEffect(() => {
    if (!fileUrl) return;
    let cancelled = false;

    setDocLoading(true);
    setError(null);

    const loadingTask = pdfjsLib.getDocument({
      url: fileUrl,
      withCredentials: false,
    });

    loadingTask.promise
      .then((pdf) => {
        if (cancelled) {
          pdf.destroy();
          return;
        }
        if (pdfDocRef.current && pdfDocRef.current !== pdf) {
          pdfDocRef.current.destroy();
        }
        pdfDocRef.current = pdf;
        onTotalPagesChange?.(pdf.numPages);
        if (currentPage > pdf.numPages) {
          onPageClamp?.(pdf.numPages);
        }
        setDocVersion((v) => v + 1);
        setDocLoading(false);
      })
      .catch((err) => {
        if (cancelled) return;
        console.error('PDF.js load error:', err);
        setError('Unable to load PDF preview.');
        setDocLoading(false);
      });

    return () => {
      cancelled = true;
      loadingTask.destroy().catch(() => {});
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fileUrl]);

  // Cleanup PDF doc on unmount
  useEffect(() => {
    return () => {
      if (renderTaskRef.current) {
        try {
          renderTaskRef.current.cancel();
        } catch (e) {
          // ignore
        }
      }
      if (pdfDocRef.current) {
        pdfDocRef.current.destroy();
        pdfDocRef.current = null;
      }
    };
  }, []);

  // Render active page only
  useEffect(() => {
    const pdf = pdfDocRef.current;
    const canvas = canvasRef.current;
    if (!pdf || !canvas || docLoading) return;

    let cancelled = false;
    const safePage = Math.max(1, Math.min(currentPage, pdf.numPages));

    setPageRendering(true);

    pdf
      .getPage(safePage)
      .then((page) => {
        if (cancelled) return;

        const baseViewport = page.getViewport({ scale: 1 });
        let effectiveScale = zoom / 100;

        if (fitWidth && containerWidth > 60) {
          const available = containerWidth - 40;
          effectiveScale = available / baseViewport.width;
          const computedPct = Math.round(effectiveScale * 100);
          if (Math.abs(computedPct - zoom) > 2) {
            onMeasuredFitZoom?.(computedPct);
          }
        }

        effectiveScale = Math.max(0.35, Math.min(effectiveScale, 3.0));
        const viewport = page.getViewport({ scale: effectiveScale });
        const outputScale = window.devicePixelRatio || 1;

        const ctx = canvas.getContext('2d');
        canvas.width = Math.floor(viewport.width * outputScale);
        canvas.height = Math.floor(viewport.height * outputScale);
        canvas.style.width = `${Math.floor(viewport.width)}px`;
        canvas.style.height = `${Math.floor(viewport.height)}px`;

        if (renderTaskRef.current) {
          try {
            renderTaskRef.current.cancel();
          } catch (e) {
            // ignore
          }
        }

        const transform = outputScale !== 1 ? [outputScale, 0, 0, outputScale, 0, 0] : null;
        const renderTask = page.render({
          canvasContext: ctx,
          transform,
          viewport,
        });
        renderTaskRef.current = renderTask;

        return renderTask.promise;
      })
      .then(() => {
        if (!cancelled) setPageRendering(false);
      })
      .catch((err) => {
        if (err?.name === 'RenderingCancelledException' || cancelled) return;
        console.error('PDF page render error:', err);
        setPageRendering(false);
      });

    return () => {
      cancelled = true;
      if (renderTaskRef.current) {
        try {
          renderTaskRef.current.cancel();
        } catch (e) {
          // ignore
        }
      }
    };
  }, [docVersion, currentPage, zoom, fitWidth, containerWidth, docLoading, onMeasuredFitZoom]);

  return (
    <div ref={containerRef} className="viewer-canvas-scroll">
      {docLoading ? (
        <div style={{ width: '100%', maxWidth: 460, display: 'flex', flexDirection: 'column', gap: 12 }}>
          <Skeleton height={24} width="55%" />
          <Skeleton height={520} borderRadius={8} />
        </div>
      ) : error ? (
        <div
          style={{
            margin: 'auto',
            textAlign: 'center',
            padding: 32,
            maxWidth: 340,
            color: 'var(--text-secondary)',
          }}
        >
          <AlertCircle size={32} color="var(--error)" style={{ marginBottom: 10 }} />
          <p style={{ fontSize: 14, color: 'var(--text-primary)', marginBottom: 8 }}>{error}</p>
          <a
            href={fileUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-secondary"
            style={{ marginTop: 8 }}
          >
            <ExternalLink size={14} />
            <span>Open in browser tab</span>
          </a>
        </div>
      ) : (
        <motion.div
          key={`${fileUrl}-${currentPage}`}
          initial={{ opacity: 0.72, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.18 }}
          className={`pdf-page-frame ${highlightPulse ? 'page-highlighted' : ''}`}
        >
          <canvas ref={canvasRef} style={{ display: 'block', opacity: pageRendering ? 0.85 : 1 }} />
        </motion.div>
      )}
    </div>
  );
}
