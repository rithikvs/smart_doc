import { useState, useEffect, useCallback, useRef } from 'react';
import { documentService } from '../services/documentService';
import { IS_API_URL_CONFIGURED, API_CONFIG_ERROR } from '../services/api';
import {
  ALLOWED_UPLOAD_EXTENSIONS,
  MAX_UPLOAD_SIZE_BYTES,
  isImageFilename,
  isPdfFilename,
} from '../utils/formatters';

function extractApiError(err, fallback) {
  if (!IS_API_URL_CONFIGURED) return API_CONFIG_ERROR;
  const detail = err?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (detail && typeof detail === 'object' && detail.message) return detail.message;

  const status = err?.response?.status;
  if (status === 401 || status === 403) {
    return 'Authentication expired or email not verified. Please sign in again.';
  }
  if (status === 413) {
    return 'File exceeds the 20 MB upload limit.';
  }
  if (status === 507) {
    return 'Cloud storage quota exceeded. Delete unused documents and retry.';
  }
  if (err?.code === 'ECONNABORTED') {
    return 'Request timed out. If the backend server was sleeping, please retry in a moment.';
  }
  if (!err?.response) {
    return 'Backend server is unreachable or starting up (cold start may take up to 45s). Please retry shortly.';
  }
  return err?.message || fallback;
}

function validateClientFile(file) {
  if (!file) return 'No file selected.';
  const name = file.name || '';
  const ext = name.includes('.') ? '.' + name.split('.').pop().toLowerCase() : '';
  const mime = (file.type || '').toLowerCase();

  const isSupportedImage =
    ['.jpg', '.jpeg', '.png', '.webp'].includes(ext) ||
    ['image/jpeg', 'image/png', 'image/webp'].includes(mime);
  const isSupportedPdf = ext === '.pdf' || mime === 'application/pdf';
  const isSupportedDoc =
    ['.docx', '.txt', '.csv'].includes(ext) ||
    [
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      'text/plain',
      'text/csv',
      'application/csv',
    ].includes(mime);

  if (!ALLOWED_UPLOAD_EXTENSIONS.includes(ext) && !isSupportedImage && !isSupportedPdf && !isSupportedDoc) {
    return 'Unsupported format. Allowed: PDF, DOCX, TXT, CSV, JPG, JPEG, PNG, or WEBP.';
  }
  if (file.size <= 0) {
    return 'Cannot upload an empty file (0 bytes).';
  }
  if (file.size > MAX_UPLOAD_SIZE_BYTES) {
    return 'File exceeds the 20 MB upload limit.';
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
  const lastFailedFileRef = useRef(null);
  const uploadInFlightRef = useRef(false);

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
      await new Promise((resolve) => setTimeout(resolve, 1500));
      const info = await documentService.getDocumentStatus(documentId);
      const st = String(info.status || '').toLowerCase();
      if (st === 'ready') {
        return info;
      }
      if (st === 'failed') {
        throw new Error(info.error_message || info.processing_error || 'Document processing failed.');
      }
      if (st === 'processing' || st === 'queued') {
        setUploadState((prev) => ({
          ...prev,
          phase: 'processing',
          progress: info.processing_progress || prev.progress,
        }));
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
        const uploadRes = await documentService.uploadDocument(
          file,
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

        let finalDocInfo = uploadRes;
        const initialStatus = String(uploadRes.status || '').toLowerCase();
        if (initialStatus !== 'ready') {
          setUploadState((prev) => ({ ...prev, progress: 100, phase: 'processing' }));
          finalDocInfo = await pollUntilReady(uploadRes.document_id, controller.signal);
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

        const isPreviewable = isPdfFilename(finalDocInfo.filename) || isImageFilename(finalDocInfo.filename);
        const localBlobUrl = isPreviewable ? URL.createObjectURL(file) : null;
        const newDoc = {
          document_id: finalDocInfo.document_id,
          filename: finalDocInfo.filename,
          document_type: finalDocInfo.document_type || (isImageFilename(finalDocInfo.filename) ? 'image' : 'pdf'),
          size: file.size,
          total_pages: finalDocInfo.total_pages || finalDocInfo.page_count,
          upload_date: 'Today',
          status: 'ready',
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
        if (err?.name === 'AbortError' || err?.code === 'ERR_CANCELED') {
          setUploadState((prev) => ({ ...prev, active: false, phase: 'idle' }));
          onToast?.(`Cancelled upload for "${file.name}".`, 'info');
          return null;
        }

        const msg = extractApiError(err, 'Failed to upload and index document.');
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
      if (!fileInput || uploadInFlightRef.current) return [];
      const files = Array.isArray(fileInput)
        ? fileInput
        : fileInput instanceof FileList
          ? Array.from(fileInput)
          : [fileInput];
      if (!files.length) return [];

      uploadInFlightRef.current = true;
      const results = [];
      try {
        for (let i = 0; i < files.length; i += 1) {
          const res = await uploadSingleFile(files[i], i + 1, files.length);
          if (res) results.push(res);
        }
        return results;
      } finally {
        uploadInFlightRef.current = false;
      }
    },
    [uploadSingleFile]
  );

  const cancelUpload = useCallback(() => {
    abortControllerRef.current?.abort();
  }, []);

  const retryUpload = useCallback(async () => {
    if (!lastFailedFileRef.current || uploadInFlightRef.current) return null;
    uploadInFlightRef.current = true;
    try {
      return await uploadSingleFile(lastFailedFileRef.current, 1, 1);
    } finally {
      uploadInFlightRef.current = false;
    }
  }, [uploadSingleFile]);

  const retryStoredDocument = useCallback(
    async (doc) => {
      const docId = doc?.document_id;
      if (!docId) return false;
      try {
        await documentService.retryProcessing(docId);
        onToast?.(`Retrying processing for "${doc.filename}"...`, 'info');
        await fetchDocuments();
        await pollUntilReady(docId, null);
        await fetchDocuments();
        onToast?.(`"${doc.filename}" is now ready for AI chat.`, 'success');
        return true;
      } catch (err) {
        onToast?.(extractApiError(err, `Retry failed for "${doc.filename}".`), 'error');
        await fetchDocuments();
        return false;
      }
    },
    [fetchDocuments, onToast, pollUntilReady]
  );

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
        onToast?.(extractApiError(err, 'Failed to rename document.'), 'error');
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
        onToast?.(extractApiError(err, `Failed to download "${filename}".`), 'error');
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
        onToast?.(extractApiError(err, 'Failed to delete document.'), 'error');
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
      onToast?.(extractApiError(err, 'Failed to clear documents.'), 'error');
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
    retryStoredDocument,
    dismissUploadCard,
    renameDocument,
    downloadDocument,
    deleteDocument,
    deleteAllDocuments,
    refreshDocuments: fetchDocuments,
  };
}
