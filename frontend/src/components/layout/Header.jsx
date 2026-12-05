import React from 'react';
import { motion } from 'framer-motion';
import {
  Menu,
  Plus,
  FileCheck,
  FileText,
  Image as ImageIcon,
  AlertTriangle,
  Search,
  PanelRight,
  PanelRightClose,
} from 'lucide-react';
import { ThemeToggle } from '../ui/ThemeToggle';
import { Tooltip } from '../ui/Tooltip';
import { ProfileMenu } from '../auth/ProfileMenu';
import { isImageFilename } from '../../utils/formatters';

export function Header({
  activeDocument,
  viewerOpen,
  theme,
  user,
  onToggleViewer,
  onToggleTheme,
  onOpenCommandPalette,
  onOpenMobileMenu,
  onNewChat,
  onOpenSettings,
  onLogout,
}) {
  const isUnindexed = Boolean(activeDocument && !activeDocument.document_id);
  const isImage = isImageFilename(activeDocument?.filename || '');

  return (
    <motion.header
      className="app-header"
      initial={{ opacity: 0, y: -6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, delay: 0.12, ease: [0.22, 1, 0.36, 1] }}
    >
      <div className="header-left">
        <button type="button" className="icon-btn header-mobile-menu" onClick={onOpenMobileMenu} aria-label="Open navigation menu">
          <Menu size={18} />
        </button>

        {onNewChat && (
          <button
            type="button"
            className="icon-btn header-mobile-new-chat"
            onClick={onNewChat}
            aria-label="New chat"
            title="New chat"
          >
            <Plus size={17} />
          </button>
        )}

        <div
          className={`doc-scope-pill ${isUnindexed ? 'unindexed' : ''}`}
          title={
            activeDocument
              ? isUnindexed
                ? `${activeDocument.filename} — not indexed in vector DB`
                : activeDocument.filename
              : 'No document selected (searching all indexed documents)'
          }
        >
          {activeDocument ? (
            isUnindexed ? (
              <AlertTriangle size={14} style={{ color: 'var(--warning)', flexShrink: 0 }} />
            ) : isImage ? (
              <ImageIcon size={14} style={{ color: 'var(--accent-primary)', flexShrink: 0 }} />
            ) : (
              <FileCheck size={14} style={{ color: 'var(--accent-primary)', flexShrink: 0 }} />
            )
          ) : (
            <FileText size={14} style={{ color: 'var(--text-muted)', flexShrink: 0 }} />
          )}
          <span className="doc-scope-pill-text">{activeDocument ? activeDocument.filename : 'All Documents'}</span>
          {activeDocument?.total_pages ? <span className="doc-scope-meta">{activeDocument.total_pages}p</span> : null}
        </div>
      </div>

      <div className="header-right">
        <Tooltip content="Command palette (Ctrl+K)">
          <button type="button" className="btn btn-secondary header-cmd-btn" onClick={onOpenCommandPalette} aria-label="Open command palette">
            <Search size={14} />
            <span className="kbd-hint header-kbd-hint">Ctrl K</span>
          </button>
        </Tooltip>

        <ThemeToggle theme={theme} onToggle={onToggleTheme} compact />

        <Tooltip content={viewerOpen ? 'Close document viewer' : 'Open document viewer'}>
          <button type="button" className={`btn btn-secondary header-viewer-btn ${viewerOpen ? 'active' : ''}`} onClick={onToggleViewer} aria-label={viewerOpen ? 'Close document viewer' : 'Toggle document viewer'}>
            {viewerOpen ? <PanelRightClose size={15} /> : <PanelRight size={15} />}
            <span className="header-viewer-label-desktop">{viewerOpen ? 'Hide Viewer' : 'View Document'}</span>
            <span className="header-viewer-label-mobile">{viewerOpen ? 'Chat' : 'Viewer'}</span>
          </button>
        </Tooltip>

        <ProfileMenu user={user} onLogout={onLogout} onOpenSettings={onOpenSettings} />
      </div>
    </motion.header>
  );
}
