import { useState, useEffect, useCallback, useRef } from 'react';
import { documentService } from '../services/documentService';
import { IMAGE_EXTENSIONS } from '../utils/formatters';

const ALLOWED_EXTENSIONS = ['.pdf', '.doc', '.docx', ...IMAGE_EXTENSIONS];

export function useDocuments({ onToast, onIndexedChatNotice }) {
  const [documents, setDocuments] = useState([]);
  const [activeDocument, setActiveDocument] = useState(null);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [uploadState, setUploadState] = useState({
    active: false,
    filename: '',
    size: 0,
    progress: 0,
    phase: 'idle',
    errorMessage: '',
  });

  const dismissTimerRef = useRef(null);

  const fetchDocuments = useCallback(async () => {
    setLoadingDocs(true);
    try {
      const list = await documentService.listDocuments();
      setDocuments(list);
      setActiveDocument((prev) => {
        if (prev) {
          const updated = list.find((d) => d.filename === prev.filename);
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
    };
  }, [fetchDocuments]);

  const uploadFile = useCallback(
    async (file) => {
      if (!file) return null;

      const ext = file.name.includes('.') ? '.' + file.name.split('.').pop().toLowerCase() : '';
      const isAllowedMimeImage = Boolean(file.type && file.type.startsWith('image/'));
      if (!ALLOWED_EXTENSIONS.includes(ext) && !isAllowedMimeImage) {
        onToast?.('Unsupported format. Please upload PDF, DOC, DOCX, or an Image file.', 'error');
        return null;
      }

      if (dismissTimerRef.current) clearTimeout(dismissTimerRef.current);

      setUploadState({
        active: true,
        filename: file.name,
        size: file.size,
        progress: 0,
        phase: 'uploading',
        errorMessage: '',
      });

      try {
        const res = await documentService.uploadDocument(file, (evt) => {
          if (evt.total) {
            const pct = Math.round((evt.loaded * 100) / evt.total);
            setUploadState((prev) => ({
              ...prev,
              progress: pct,
              phase: pct >= 100 ? 'processing' : 'uploading',
            }));
          }
        });

        setUploadState({
          active: true,
          filename: res.filename,
          size: file.size,
          progress: 100,
          phase: 'success',
          errorMessage: '',
        });

        const localBlobUrl = URL.createObjectURL(file);
        const newDoc = {
          document_id: res.document_id,
          filename: res.filename,
          size: file.size,
          upload_date: 'Today',
          status: 'Ready',
          fileUrl: localBlobUrl,
        };

        setActiveDocument(newDoc);
        await fetchDocuments();
        onToast?.(`"${res.filename}" indexed and ready.`, 'success');
        onIndexedChatNotice?.(res.filename, res.document_id);

        dismissTimerRef.current = setTimeout(() => {
          setUploadState((prev) => ({ ...prev, active: false, phase: 'idle' }));
        }, 2600);

        return newDoc;
      } catch (err) {
        const msg =
          err.response?.data?.detail ||
          (err.code === 'ECONNABORTED'
            ? 'Upload timed out. Please try a smaller file.'
            : !err.response
              ? 'Cannot reach Aazhi AI backend. Check API server / CORS settings.'
              : 'Failed to upload and index document.');
        setUploadState({
          active: true,
          filename: file.name,
          size: file.size,
          progress: 0,
          phase: 'error',
          errorMessage: msg,
        });
        onToast?.(msg, 'error');

        dismissTimerRef.current = setTimeout(() => {
          setUploadState((prev) => ({ ...prev, active: false, phase: 'idle' }));
        }, 4200);

        return null;
      }
    },
    [fetchDocuments, onIndexedChatNotice, onToast]
  );

  const dismissUploadCard = useCallback(() => {
    if (dismissTimerRef.current) clearTimeout(dismissTimerRef.current);
    setUploadState((prev) => ({ ...prev, active: false, phase: 'idle' }));
  }, []);

  const deleteDocument = useCallback(
    async (filename) => {
      try {
        await documentService.deleteDocument(filename);
        setDocuments((prev) => {
          const remaining = prev.filter((d) => d.filename !== filename);
          setActiveDocument((curr) => {
            if (curr?.filename === filename) {
              return remaining.length > 0 ? remaining[0] : null;
            }
            return curr;
          });
          return remaining;
        });
        onToast?.(`Deleted "${filename}".`, 'info');
        return true;
      } catch (err) {
        onToast?.(err.response?.data?.detail || `Failed to delete "${filename}".`, 'error');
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
    uploadFile,
    dismissUploadCard,
    deleteDocument,
    deleteAllDocuments,
    refreshDocuments: fetchDocuments,
  };
}
