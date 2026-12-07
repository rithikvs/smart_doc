import { useState, useEffect, useCallback, useRef } from 'react';
import { documentService } from '../services/documentService';
import {
  ALLOWED_UPLOAD_EXTENSIONS,
  MAX_IMAGE_SIZE_BYTES,
  MAX_PDF_SIZE_BYTES,
  isImageFilename,
  isPdfFilename,
} from '../utils/formatters';

function validateClientFile(file) {
  if (!file) return 'No file selected.';
  const name = file.name || '';
  const ext = name.includes('.') ? '.' + name.split('.').pop().toLowerCase() : '';
  const mime = (file.type || '').toLowerCase();

  const isSupportedImage =
    ['.jpg', '.jpeg', '.png', '.webp'].includes(ext) ||
    ['image/jpeg', 'image/png', 'image/webp'].includes(mime);
  const isSupportedPdf = ext === '.pdf' || mime === 'application/pdf';

  if (!ALLOWED_UPLOAD_EXTENSIONS.includes(ext) && !isSupportedImage && !isSupportedPdf) {
    return 'Unsupported format. Please upload PDF, JPG, JPEG, PNG, or WEBP files.';
  }
  if (file.size <= 0) {
    return 'Cannot upload an empty file (0 bytes).';
  }
  if (isSupportedPdf || isPdfFilename(name)) {
    if (file.size > MAX_PDF_SIZE_BYTES) {
      return 'PDF exceeds the 25 MB upload limit.';
    }
  } else if (isSupportedImage || isImageFilename(name)) {
    if (file.size > MAX_IMAGE_SIZE_BYTES) {
      return 'Image exceeds the 20 MB upload limit.';
    }
  }
  return null;
}

export function useDocuments({ onToast, onIndexedChatNotice }) {
  const [documents, setDocuments] = useState([]);
  const [activeDocument, setActiveDocument] = useState(null);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [uploadState, setUploadState] = useState({
    active: false,
    filename: '',
    size: 0,
    progress: 0,
    phase: 'idle', // idle | uploading | uploaded | processing | success | error
    errorMessage: '',
    queueTotal: 0,
    queueIndex: 0,
    canRetry: false,
  });

  const dismissTimerRef = useRef(null);
  const abortControllerRef = useRef(null);
  const pendingDocIdRef = useRef(null);
  const lastFailedFileRef = useRef(null);

  const fetchDocuments = useCallback(async () => {
    setLoadingDocs(true);
    try {
      const list = await documentService.listDocuments();
      setDocuments(list);
      setActiveDocument((prev) => {
        if (prev) {
          const updated = list.find((d) => d.document_id === prev.document_id || d.filename === prev.filename);
          return updated ? { ...prev, ...updated } : null;
        }
        return list.length > 0 ? list[0] : null;
      });
    } catch (err) {
      console.error('Failed to fetch documents:', err);
    } finally {
      setLoadingDocs(false);
    }
  }, []);

  useEffect(() => {
    fetchDocuments();
    return () => {
      if (dismissTimerRef.current) clearTimeout(dismissTimerRef.current);
      abortControllerRef.current?.abort();
    };
  }, [fetchDocuments]);

  const pollUntilReady = useCallback(async (documentId, signal) => {
    for (let attempt = 0; attempt < 90; attempt += 1) {
      if (signal?.aborted) throw new DOMException('Upload cancelled', 'AbortError');
      await new Promise((resolve) => setTimeout(resolve, 1100));
      const info = await documentService.getDocumentStatus(documentId);
      if (info.status === 'Ready') {
        return info;
      }
      if (info.status === 'Failed') {
        throw new Error(info.processing_error || 'Document processing failed.');
      }
    }
    throw new Error('Processing took longer than expected. Refresh documents shortly.');
  }, []);

  const uploadSingleFile = useCallback(
    async (file, queueIndex = 1, queueTotal = 1) => {
      const validationError = validateClientFile(file);
      if (validationError) {
        onToast?.(validationError, 'error');
        return null;
      }

      if (dismissTimerRef.current) clearTimeout(dismissTimerRef.current);
      const controller = new AbortController();
      abortControllerRef.current = controller;
      pendingDocIdRef.current = null;
      lastFailedFileRef.current = file;

      setUploadState({
        active: true,
        filename: file.name,
        size: file.size,
        progress: 0,
        phase: 'uploading',
        errorMessage: '',
        queueIndex,
        queueTotal,
        canRetry: false,
      });

      try {
        let finalDocInfo;
        let usedDirectPresign = false;
        let authRes = null;

        try {
          // 1) Authorize presigned PUT URL with Neon Object Storage
          authRes = await documentService.authorizeUpload(
            {
              filename: file.name,
              contentType: file.type,
              fileSize: file.size,
            },
            controller.signal
          );
          pendingDocIdRef.current = authRes.document_id;

          // 2) Direct browser upload to Neon Object Storage
          await documentService.uploadToPresignedUrl(
            authRes.upload_url,
            file,
            authRes.content_type,
            (evt) => {
              if (evt.total) {
                const pct = Math.min(100, Math.round((evt.loaded * 100) / evt.total));
                setUploadState((prev) => ({
                  ...prev,
                  progress: pct,
                  phase: pct >= 100 ? 'uploaded' : 'uploading',
                }));
              }
            },
            controller.signal
          );

          usedDirectPresign = true;
        } catch (presignOrPutErr) {
          if (presignOrPutErr?.name === 'AbortError' || presignOrPutErr?.code === 'ERR_CANCELED') {
            throw presignOrPutErr;
          }
          // Clean up any partial presigned intent before falling back cleanly
          if (pendingDocIdRef.current) {
            await documentService.abortUpload(pendingDocIdRef.current);
            pendingDocIdRef.current = null;
          }
          // If client rejected at authorize step (400/401/403/429), surface that exact validation/auth error immediately
          const authStatus = presignOrPutErr?.response?.status;
          const isAuthStepError = Boolean(authStatus && authStatus !== 503 && !authRes);
          if (isAuthStepError) {
            throw presignOrPutErr;
          }

          // Smooth fallback: upload via FastAPI multipart endpoint (still stores privately in Neon S3 + pgvector)
          setUploadState((prev) => ({ ...prev, progress: 0, phase: 'uploading' }));
          finalDocInfo = await documentService.uploadDocumentMultipart(
            file,
            (evt) => {
              if (evt.total) {
                const pct = Math.min(100, Math.round((evt.loaded * 100) / evt.total));
                setUploadState((prev) => ({
                  ...prev,
                  progress: pct,
                  phase: pct >= 100 ? 'processing' : 'uploading',
                }));
              }
            },
            controller.signal
          );
        }

        if (usedDirectPresign && authRes) {
          setUploadState((prev) => ({ ...prev, progress: 100, phase: 'uploaded' }));
          // 3) Notify FastAPI to verify object magic bytes/EXIF and trigger pgvector indexing
          await documentService.completeUpload(authRes.document_id, controller.signal);
          pendingDocIdRef.current = null;
          setUploadState((prev) => ({ ...prev, phase: 'processing' }));
          finalDocInfo = await pollUntilReady(authRes.document_id, controller.signal);
        }

        lastFailedFileRef.current = null;
        setUploadState({
          active: true,
          filename: finalDocInfo.filename,
          size: file.size,
          progress: 100,
          phase: 'success',
          errorMessage: '',
          queueIndex,
          queueTotal,
          canRetry: false,
        });

        const localBlobUrl = URL.createObjectURL(file);
        const newDoc = {
          document_id: finalDocInfo.document_id,
          filename: finalDocInfo.filename,
          document_type: finalDocInfo.document_type || (isImageFilename(finalDocInfo.filename) ? 'image' : 'pdf'),
          size: file.size,
          total_pages: finalDocInfo.total_pages,
          upload_date: 'Today',
          status: 'Ready',
          fileUrl: localBlobUrl,
        };

        setActiveDocument(newDoc);
        await fetchDocuments();
        onToast?.(`"${finalDocInfo.filename}" ready for AI chat.`, 'success');
        onIndexedChatNotice?.(finalDocInfo.filename, finalDocInfo.document_id);

        if (queueIndex >= queueTotal) {
          dismissTimerRef.current = setTimeout(() => {
            setUploadState((prev) => ({ ...prev, active: false, phase: 'idle' }));
          }, 2800);
        }
        return newDoc;
      } catch (err) {
        if (pendingDocIdRef.current) {
          await documentService.abortUpload(pendingDocIdRef.current);
          pendingDocIdRef.current = null;
        }

        if (err?.name === 'AbortError' || err?.code === 'ERR_CANCELED') {
          setUploadState((prev) => ({ ...prev, active: false, phase: 'idle' }));
          onToast?.(`Cancelled upload for "${file.name}".`, 'info');
          return null;
        }

        const msg =
          err.response?.data?.detail ||
          err.message ||
          (!err.response
            ? 'Cannot reach cloud storage or backend server. Check CORS / network and retry.'
            : 'Failed to upload and index document.');
        setUploadState({
          active: true,
          filename: file.name,
          size: file.size,
          progress: 0,
          phase: 'error',
          errorMessage: msg,
          queueIndex,
          queueTotal,
          canRetry: true,
        });
        onToast?.(msg, 'error');
        return null;
      } finally {
        abortControllerRef.current = null;
      }
    },
    [fetchDocuments, onIndexedChatNotice, onToast, pollUntilReady]
  );

  const uploadFiles = useCallback(
    async (fileInput) => {
      if (!fileInput) return [];
      const files = Array.isArray(fileInput)
        ? fileInput
        : fileInput instanceof FileList
          ? Array.from(fileInput)
          : [fileInput];
      const results = [];
      for (let i = 0; i < files.length; i += 1) {
        const res = await uploadSingleFile(files[i], i + 1, files.length);
        if (res) results.push(res);
      }
      return results;
    },
    [uploadSingleFile]
  );

  const cancelUpload = useCallback(async () => {
    abortControllerRef.current?.abort();
    if (pendingDocIdRef.current) {
      await documentService.abortUpload(pendingDocIdRef.current);
      pendingDocIdRef.current = null;
    }
  }, []);

  const retryUpload = useCallback(async () => {
    if (!lastFailedFileRef.current) return null;
    return uploadSingleFile(lastFailedFileRef.current, 1, 1);
  }, [uploadSingleFile]);

  const dismissUploadCard = useCallback(() => {
    if (dismissTimerRef.current) clearTimeout(dismissTimerRef.current);
    setUploadState((prev) => ({ ...prev, active: false, phase: 'idle' }));
  }, []);

  const renameDocument = useCallback(
    async (fileRef, newFilename) => {
      try {
        const updated = await documentService.renameDocument(fileRef, newFilename);
        setDocuments((prev) =>
          prev.map((d) => (d.document_id === updated.document_id || d.filename === fileRef ? { ...d, ...updated } : d))
        );
        setActiveDocument((curr) =>
          curr && (curr.document_id === updated.document_id || curr.filename === fileRef) ? { ...curr, ...updated } : curr
        );
        onToast?.(`Renamed to "${updated.filename}".`, 'success');
        return updated;
      } catch (err) {
        onToast?.(err.response?.data?.detail || 'Failed to rename document.', 'error');
        return null;
      }
    },
    [onToast]
  );

  const downloadDocument = useCallback(
    async (fileRef, filename) => {
      try {
        await documentService.downloadOriginal(fileRef, filename);
      } catch (err) {
        onToast?.(err.response?.data?.detail || `Failed to download "${filename}".`, 'error');
      }
    },
    [onToast]
  );

  const deleteDocument = useCallback(
    async (fileRef) => {
      try {
        await documentService.deleteDocument(fileRef);
        setDocuments((prev) => {
          const remaining = prev.filter((d) => d.filename !== fileRef && d.document_id !== fileRef);
          setActiveDocument((curr) => {
            if (curr && (curr.filename === fileRef || curr.document_id === fileRef)) {
              return remaining.length > 0 ? remaining[0] : null;
            }
            return curr;
          });
          return remaining;
        });
        onToast?.('Document deleted.', 'info');
        return true;
      } catch (err) {
        onToast?.(err.response?.data?.detail || 'Failed to delete document.', 'error');
        return false;
      }
    },
    [onToast]
  );

  const deleteAllDocuments = useCallback(async () => {
    try {
      await documentService.deleteAllDocuments();
      setDocuments([]);
      setActiveDocument(null);
      onToast?.('All uploaded documents and vector index cleared.', 'info');
      return true;
    } catch (err) {
      onToast?.(err.response?.data?.detail || 'Failed to clear documents.', 'error');
      return false;
    }
  }, [onToast]);

  return {
    documents,
    activeDocument,
    setActiveDocument,
    loadingDocs,
    uploadState,
    uploadFile: uploadSingleFile,
    uploadFiles,
    cancelUpload,
    retryUpload,
    dismissUploadCard,
    renameDocument,
    downloadDocument,
    deleteDocument,
    deleteAllDocuments,
    refreshDocuments: fetchDocuments,
  };
}
