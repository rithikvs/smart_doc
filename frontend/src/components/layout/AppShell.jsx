import React, { useState, useRef, useEffect, useCallback } from 'react';
import { Sidebar } from './Sidebar';
import { MobileDrawer } from './MobileDrawer';
import { Header } from './Header';
import { ResizablePanel } from './ResizablePanel';
import { ChatWorkspace } from '../chat/ChatWorkspace';
import { DocumentViewer } from '../documents/DocumentViewer';
import { UploadDropzone } from '../documents/UploadDropzone';
import { UploadProgress } from '../documents/UploadProgress';
import { CommandPalette } from '../ui/CommandPalette';
import { Modal } from '../ui/Modal';
import { Button } from '../ui/Button';
import { ThemeToggle } from '../ui/ThemeToggle';
import { ToastStack } from '../ui/Toast';
import { chatService } from '../../services/chatService';
import { API_CONFIG_ERROR, IS_API_URL_CONFIGURED } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { AccountSecurityPanel } from '../auth/AccountSecurityPanel';
import { CheckCircle2, AlertCircle } from 'lucide-react';

export function AppShell({
  theme,
  onToggleTheme,
  chat,
  docs,
  toasts,
  onToast,
  onDismissToast,
  commandPaletteOpen,
  setCommandPaletteOpen,
}) {
  const { user, logout } = useAuth();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [inputMessage, setInputMessage] = useState('');

  const [viewerOpen, setViewerOpen] = useState(false);
  const [viewerPage, setViewerPage] = useState(1);
  const [viewerTotalPages, setViewerTotalPages] = useState(0);
  const [viewerZoom, setViewerZoom] = useState(100);
  const [viewerFitWidth, setViewerFitWidth] = useState(true);
  const [viewerFullscreen, setViewerFullscreen] = useState(false);
  const [highlightPulse, setHighlightPulse] = useState(false);

  const [isDraggingFile, setIsDraggingFile] = useState(false);
  const dragCounterRef = useRef(0);

  const [settingsOpen, setSettingsOpen] = useState(false);
  const [backendStatus, setBackendStatus] = useState({
    healthy: true,
    geminiStatus: 'Active',
    database: 'Cloud Firestore',
  });
  const [confirmState, setConfirmState] = useState({
    isOpen: false,
    title: '',
    description: '',
    confirmLabel: 'Delete',
    onConfirm: null,
  });

  const fileInputRef = useRef(null);

  useEffect(() => {
    if (!settingsOpen) return;
    chatService
      .getHealth()
      .then((status) => setBackendStatus(status))
      .catch(() => setBackendStatus({ healthy: false, geminiStatus: 'Offline', database: 'Unavailable' }));
  }, [settingsOpen]);

  useEffect(() => {
    const hasFiles = (e) => e.dataTransfer && Array.from(e.dataTransfer.types || []).includes('Files');

    const handleDragEnter = (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      dragCounterRef.current += 1;
      setIsDraggingFile(true);
    };

    const handleDragOver = (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
    };

    const handleDragLeave = (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      dragCounterRef.current = Math.max(0, dragCounterRef.current - 1);
      if (dragCounterRef.current === 0) setIsDraggingFile(false);
    };

    const handleDrop = (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      dragCounterRef.current = 0;
      setIsDraggingFile(false);
      if (e.dataTransfer?.files?.length) {
        docs.uploadFiles(e.dataTransfer.files);
      }
    };

    window.addEventListener('dragenter', handleDragEnter);
    window.addEventListener('dragover', handleDragOver);
    window.addEventListener('dragleave', handleDragLeave);
    window.addEventListener('drop', handleDrop);

    return () => {
      window.removeEventListener('dragenter', handleDragEnter);
      window.removeEventListener('dragover', handleDragOver);
      window.removeEventListener('dragleave', handleDragLeave);
      window.removeEventListener('drop', handleDrop);
    };
  }, [docs]);

  const triggerFileInput = useCallback(() => {
    fileInputRef.current?.click();
  }, []);

  const handleSelectDocument = useCallback(
    (doc) => {
      docs.setActiveDocument(doc);
      setViewerPage(1);
      setViewerOpen(true);
      setMobileDrawerOpen(false);
    },
    [docs]
  );

  const handleCitationClick = useCallback(
    (pageNum, messageDocFilename) => {
      let targetDoc = null;

      if (messageDocFilename) {
        targetDoc = docs.documents.find((d) => d.filename === messageDocFilename) || null;
        if (!targetDoc && docs.activeDocument?.filename === messageDocFilename) {
          targetDoc = docs.activeDocument;
        }
      } else if (docs.documents.length === 1) {
        targetDoc = docs.documents[0];
      } else if (docs.activeDocument && docs.activeDocument.document_id) {
        targetDoc = docs.activeDocument;
      }

      if (!targetDoc) {
        onToast?.('Source document identity is ambiguous or deleted. Please select the document manually.', 'warning');
        return;
      }

      docs.setActiveDocument(targetDoc);
      setViewerPage(pageNum);
      setViewerOpen(true);
      setHighlightPulse(true);
      setTimeout(() => setHighlightPulse(false), 1400);
    },
    [docs, onToast]
  );

  const handleOpenViewerForFilename = useCallback(
    (filename) => {
      const target = docs.documents.find((d) => d.filename === filename);
      if (!target) {
        onToast?.(`Document "${filename}" is no longer available.`, 'warning');
        return;
      }
      docs.setActiveDocument(target);
      setViewerOpen(true);
    },
    [docs, onToast]
  );

  const handleSendMessage = useCallback(async () => {
    if (!inputMessage.trim() || chat.loading) return;

    const docStatus = String(docs.activeDocument?.status || '').toLowerCase();
    if (docs.activeDocument && ['uploaded', 'queued', 'processing'].includes(docStatus)) {
      onToast?.(`"${docs.activeDocument.filename}" is still indexing. Please wait a few seconds.`, 'info');
      return;
    }

    const textToSend = inputMessage;
    setInputMessage('');

    await chat.sendMessage({
      text: textToSend,
      documentId: docs.activeDocument?.document_id || null,
      documentFilename: docs.activeDocument?.filename || null,
    });
  }, [inputMessage, chat, docs.activeDocument, onToast]);

  const handleRegenerate = useCallback(
    (msgId) => {
      chat.regenerateResponse({
        msgId,
        documentId: docs.activeDocument?.document_id || null,
        documentFilename: docs.activeDocument?.filename || null,
      });
    },
    [chat, docs.activeDocument]
  );

  const requestDeleteConversation = (conv) => {
    setConfirmState({
      isOpen: true,
      title: 'Delete Conversation',
      description: `Are you sure you want to delete "${conv.title}"? This action cannot be undone.`,
      confirmLabel: 'Delete Chat',
      onConfirm: async () => {
        setConfirmState((prev) => ({ ...prev, isOpen: false }));
        await chat.deleteConversation(conv.id);
      },
    });
  };

  const requestDeleteDocument = (filename) => {
    setConfirmState({
      isOpen: true,
      title: 'Delete Document',
      description: `Delete "${filename}" from Appwrite Storage and remove its embeddings from Cloud Firestore?`,
      confirmLabel: 'Delete Document',
      onConfirm: async () => {
        setConfirmState((prev) => ({ ...prev, isOpen: false }));
        const deleted = await docs.deleteDocument(filename);
        if (deleted && docs.activeDocument?.filename === filename && docs.documents.length <= 1) {
          setViewerOpen(false);
        }
      },
    });
  };

  const requestClearAllDocuments = () => {
    setConfirmState({
      isOpen: true,
      title: 'Clear All Documents',
      description: 'This will permanently delete all of your uploaded files and reset your vector index. Continue?',
      confirmLabel: 'Clear All',
      onConfirm: async () => {
        setConfirmState((prev) => ({ ...prev, isOpen: false }));
        const ok = await docs.deleteAllDocuments();
        if (ok) setViewerOpen(false);
      },
    });
  };

  const isUploading = docs.uploadState.phase === 'uploading' || docs.uploadState.phase === 'processing';
  const processingFilename = isUploading ? docs.uploadState.filename : null;

  return (
    <div className="app-shell">
      <input
        ref={fileInputRef}
        type="file"
        multiple
        accept=".pdf,.docx,.txt,.csv,.jpg,.jpeg,.png,.webp,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain,text/csv,image/jpeg,image/png,image/webp"
        style={{ display: 'none' }}
        onChange={(e) => {
          if (e.target.files?.length) {
            docs.uploadFiles(e.target.files);
          }
          e.target.value = '';
        }}
      />

      <Sidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        conversations={chat.conversations}
        activeConvId={chat.activeConvId}
        onSelectConversation={(id) => chat.setActiveConvId(id)}
        onNewChat={chat.createNewChat}
        onRenameConversation={chat.renameConversation}
        onDeleteConversation={requestDeleteConversation}
        documents={docs.documents}
        activeDocument={docs.activeDocument}
        isProcessingFilename={processingFilename}
        onSelectDocument={handleSelectDocument}
        onRenameDocument={docs.renameDocument}
        onDownloadDocument={docs.downloadDocument}
        onRetryDocument={docs.retryStoredDocument}
        onRequestDeleteDocument={requestDeleteDocument}
        onRequestClearAllDocs={requestClearAllDocuments}
        onUploadClick={triggerFileInput}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      <MobileDrawer isOpen={mobileDrawerOpen} onClose={() => setMobileDrawerOpen(false)}>
        <Sidebar
          isMobile
          collapsed={false}
          conversations={chat.conversations}
          activeConvId={chat.activeConvId}
          onSelectConversation={(id) => {
            chat.setActiveConvId(id);
            setMobileDrawerOpen(false);
          }}
          onNewChat={async () => {
            await chat.createNewChat();
            setMobileDrawerOpen(false);
          }}
          onRenameConversation={chat.renameConversation}
          onDeleteConversation={requestDeleteConversation}
          documents={docs.documents}
          activeDocument={docs.activeDocument}
          isProcessingFilename={processingFilename}
          onSelectDocument={handleSelectDocument}
          onRenameDocument={docs.renameDocument}
          onDownloadDocument={docs.downloadDocument}
          onRetryDocument={docs.retryStoredDocument}
          onRequestDeleteDocument={requestDeleteDocument}
          onRequestClearAllDocs={requestClearAllDocuments}
          onUploadClick={() => {
            setMobileDrawerOpen(false);
            triggerFileInput();
          }}
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          onOpenSettings={() => {
            setMobileDrawerOpen(false);
            setSettingsOpen(true);
          }}
        />
      </MobileDrawer>

      <main className="workspace-main">
        <div className="workspace-ambient-light" aria-hidden="true" />

        <Header
          activeDocument={docs.activeDocument}
          viewerOpen={viewerOpen}
          theme={theme}
          user={user}
          onToggleViewer={() => setViewerOpen((v) => !v)}
          onToggleTheme={onToggleTheme}
          onOpenCommandPalette={() => setCommandPaletteOpen(true)}
          onOpenMobileMenu={() => setMobileDrawerOpen(true)}
          onOpenSettings={() => setSettingsOpen(true)}
          onLogout={logout}
        />

        {!IS_API_URL_CONFIGURED && (
          <div
            role="alert"
            style={{
              margin: '8px 16px 0',
              padding: '10px 14px',
              borderRadius: 8,
              background: 'var(--error-bg)',
              color: 'var(--error)',
              fontSize: 12.5,
              display: 'flex',
              alignItems: 'center',
              gap: 8,
            }}
          >
            <AlertCircle size={15} style={{ flexShrink: 0 }} />
            <span>{API_CONFIG_ERROR}</span>
          </div>
        )}

        <ChatWorkspace
          messages={chat.messages}
          loading={chat.loading || chat.loadingMessages}
          elapsedTimer={chat.elapsedTimer}
          uploading={isUploading}
          uploadPhase={docs.uploadState.phase}
          activeDocument={docs.activeDocument}
          inputMessage={inputMessage}
          onInputChange={setInputMessage}
          onSendMessage={handleSendMessage}
          onAttachClick={triggerFileInput}
          onNewChat={chat.createNewChat}
          onClearDocumentScope={() => docs.setActiveDocument(null)}
          onCitationClick={handleCitationClick}
          onRegenerate={handleRegenerate}
          onLike={(id) => chat.toggleFeedback(id, 'like')}
          onDislike={(id) => chat.toggleFeedback(id, 'dislike')}
          onOpenViewer={handleOpenViewerForFilename}
          onDeleteMessage={chat.deleteMessage}
          onToast={onToast}
        />
      </main>

      <ResizablePanel isOpen={viewerOpen}>
        <DocumentViewer
          document={docs.activeDocument}
          currentPage={viewerPage}
          totalPages={viewerTotalPages}
          zoom={viewerZoom}
          fitWidth={viewerFitWidth}
          highlightPulse={highlightPulse}
          isFullscreen={viewerFullscreen}
          onPageChange={setViewerPage}
          onTotalPagesChange={setViewerTotalPages}
          onZoomIn={() => {
            setViewerFitWidth(false);
            setViewerZoom((z) => Math.min(240, z + 15));
          }}
          onZoomOut={() => {
            setViewerFitWidth(false);
            setViewerZoom((z) => Math.max(50, z - 15));
          }}
          onFitWidth={() => setViewerFitWidth(true)}
          onResetZoom={() => {
            setViewerFitWidth(false);
            setViewerZoom(100);
          }}
          onMeasuredFitZoom={(computedPct) => setViewerZoom(computedPct)}
          onToggleFullscreen={() => setViewerFullscreen((f) => !f)}
          onDownloadDocument={docs.downloadDocument}
          onRenameDocument={docs.renameDocument}
          onDeleteDocument={requestDeleteDocument}
          onClose={() => {
            setViewerFullscreen(false);
            setViewerOpen(false);
          }}
        />
      </ResizablePanel>

      <UploadDropzone isDragging={isDraggingFile} />
      <UploadProgress
        uploadState={docs.uploadState}
        onCancel={docs.cancelUpload}
        onRetry={docs.retryUpload}
        onOpenPreview={() => {
          setViewerPage(1);
          setViewerOpen(true);
          docs.dismissUploadCard();
        }}
        onDismiss={docs.dismissUploadCard}
      />

      <CommandPalette
        isOpen={commandPaletteOpen}
        onClose={() => setCommandPaletteOpen(false)}
        conversations={chat.conversations}
        documents={docs.documents}
        theme={theme}
        onNewChat={chat.createNewChat}
        onUploadClick={triggerFileInput}
        onToggleViewer={() => setViewerOpen((v) => !v)}
        onToggleSidebar={() => setSidebarCollapsed((c) => !c)}
        onToggleTheme={onToggleTheme}
        onClearSearch={() => setSearchQuery('')}
        onSelectConversation={(id) => chat.setActiveConvId(id)}
        onSelectDocument={handleSelectDocument}
      />

      <Modal
        isOpen={confirmState.isOpen}
        onClose={() => setConfirmState((prev) => ({ ...prev, isOpen: false }))}
        title={confirmState.title}
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmState((prev) => ({ ...prev, isOpen: false }))}>
              Cancel
            </Button>
            <Button variant="danger" onClick={confirmState.onConfirm}>
              {confirmState.confirmLabel}
            </Button>
          </>
        }
      >
        <p>{confirmState.description}</p>
      </Modal>

      <Modal
        isOpen={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        title="Workspace Settings"
        footer={
          <Button variant="secondary" onClick={() => setSettingsOpen(false)}>
            Done
          </Button>
        }
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', paddingBottom: 12, borderBottom: '1px solid var(--border-subtle)' }}>
            <div>
              <div style={{ color: 'var(--text-primary)', fontWeight: 500 }}>Appearance</div>
              <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>Switch between Dark and Light themes</div>
            </div>
            <ThemeToggle theme={theme} onToggle={onToggleTheme} />
          </div>

          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', paddingBottom: 12, borderBottom: '1px solid var(--border-subtle)' }}>
            <span>Backend Health</span>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, color: backendStatus.healthy ? 'var(--success)' : 'var(--error)', fontWeight: 500 }}>
              {backendStatus.healthy ? <CheckCircle2 size={14} /> : <AlertCircle size={14} />}
              {backendStatus.healthy ? 'Healthy' : 'Disconnected'}
            </span>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', paddingBottom: 12, borderBottom: '1px solid var(--border-subtle)' }}>
            <span>Gemini API Status</span>
            <span style={{ color: backendStatus.geminiStatus === 'Active' ? 'var(--success)' : 'var(--warning)', fontWeight: 500 }}>
              {backendStatus.geminiStatus}
            </span>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', paddingBottom: 12, borderBottom: '1px solid var(--border-subtle)' }}>
            <span>Database Storage</span>
            <span style={{ color: 'var(--text-primary)', fontWeight: 500 }}>
              {backendStatus.database}
            </span>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span>Command Palette Shortcut</span>
            <span className="kbd-hint">Ctrl + K / Cmd + K</span>
          </div>

          <AccountSecurityPanel onToast={onToast} />
        </div>
      </Modal>

      <ToastStack toasts={toasts} onDismiss={onDismissToast} />
    </div>
  );
}
