import React, { useState, useEffect, useMemo, useRef } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Search,
  Plus,
  Upload,
  PanelRight,
  PanelLeft,
  Sun,
  Moon,
  MessageSquare,
  FileText,
  Eraser,
} from 'lucide-react';

export function CommandPalette({
  isOpen,
  onClose,
  conversations,
  documents,
  theme,
  onNewChat,
  onUploadClick,
  onToggleViewer,
  onToggleSidebar,
  onToggleTheme,
  onClearSearch,
  onSelectConversation,
  onSelectDocument,
}) {
  const [query, setQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef(null);

  useEffect(() => {
    if (isOpen) {
      setQuery('');
      setSelectedIndex(0);
      setTimeout(() => inputRef.current?.focus(), 40);
    }
  }, [isOpen]);

  const items = useMemo(() => {
    const q = query.trim().toLowerCase();

    const quickActions = [
      {
        id: 'act-new-chat',
        group: 'Actions',
        label: 'New chat',
        hint: 'Start fresh conversation',
        icon: Plus,
        action: onNewChat,
      },
      {
        id: 'act-upload',
        group: 'Actions',
        label: 'Upload document',
        hint: 'PDF, DOC, DOCX',
        icon: Upload,
        action: onUploadClick,
      },
      {
        id: 'act-viewer',
        group: 'Actions',
        label: 'Toggle document viewer',
        hint: 'Show or hide split preview',
        icon: PanelRight,
        action: onToggleViewer,
      },
      {
        id: 'act-sidebar',
        group: 'Actions',
        label: 'Toggle sidebar',
        hint: 'Expand or collapse navigation',
        icon: PanelLeft,
        action: onToggleSidebar,
      },
      {
        id: 'act-theme',
        group: 'Actions',
        label: `Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`,
        hint: 'Appearance',
        icon: theme === 'dark' ? Sun : Moon,
        action: onToggleTheme,
      },
      {
        id: 'act-clear-search',
        group: 'Actions',
        label: 'Clear sidebar search',
        hint: 'Reset filters',
        icon: Eraser,
        action: onClearSearch,
      },
    ].filter((a) => !q || a.label.toLowerCase().includes(q) || a.hint.toLowerCase().includes(q));

    const convItems = conversations
      .filter((c) => !q || c.title.toLowerCase().includes(q))
      .slice(0, 5)
      .map((c) => ({
        id: `conv-${c.id}`,
        group: 'Conversations',
        label: c.title,
        hint: c.date || 'Recent',
        icon: MessageSquare,
        action: () => onSelectConversation(c.id),
      }));

    const docItems = documents
      .filter((d) => !q || d.filename.toLowerCase().includes(q))
      .slice(0, 6)
      .map((d) => ({
        id: `doc-${d.filename}`,
        group: 'Documents',
        label: d.filename,
        hint: d.status || 'Ready',
        icon: FileText,
        action: () => onSelectDocument(d),
      }));

    return [...quickActions, ...convItems, ...docItems];
  }, [
    query,
    conversations,
    documents,
    theme,
    onNewChat,
    onUploadClick,
    onToggleViewer,
    onToggleSidebar,
    onToggleTheme,
    onClearSearch,
    onSelectConversation,
    onSelectDocument,
  ]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  const handleKeyDown = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedIndex((prev) => (items.length ? (prev + 1) % items.length : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedIndex((prev) => (items.length ? (prev - 1 + items.length) % items.length : 0));
    } else if (e.key === 'Enter' && items[selectedIndex]) {
      e.preventDefault();
      items[selectedIndex].action?.();
      onClose();
    } else if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
    }
  };

  let lastGroup = '';

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          className="modal-backdrop"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.16 }}
          onClick={onClose}
          role="dialog"
          aria-modal="true"
          aria-label="Command palette"
        >
          <motion.div
            className="cmd-panel"
            initial={{ opacity: 0, y: -12, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -10, scale: 0.97 }}
            transition={{ type: 'spring', stiffness: 320, damping: 30 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="cmd-input-row">
              <Search size={16} style={{ color: 'var(--text-muted)', flexShrink: 0 }} />
              <input
                ref={inputRef}
                type="text"
                className="cmd-input"
                placeholder="Type a command or search chats and documents..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={handleKeyDown}
              />
              <span className="kbd-hint">ESC</span>
            </div>

            <div className="cmd-list" role="listbox">
              {items.length === 0 ? (
                <div style={{ padding: '24px 12px', textAlign: 'center', fontSize: 13, color: 'var(--text-muted)' }}>
                  No matching commands, conversations, or documents.
                </div>
              ) : (
                items.map((item, idx) => {
                  const Icon = item.icon;
                  const showGroup = item.group !== lastGroup;
                  lastGroup = item.group;

                  return (
                    <React.Fragment key={item.id}>
                      {showGroup && <div className="cmd-group-label">{item.group}</div>}
                      <button
                        type="button"
                        role="option"
                        aria-selected={idx === selectedIndex}
                        className={`cmd-item ${idx === selectedIndex ? 'selected' : ''}`}
                        onMouseEnter={() => setSelectedIndex(idx)}
                        onClick={() => {
                          item.action?.();
                          onClose();
                        }}
                      >
                        <div className="cmd-item-left">
                          <Icon size={15} style={{ flexShrink: 0 }} />
                          <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {item.label}
                          </span>
                        </div>
                        <span style={{ fontSize: 11.5, color: 'var(--text-muted)', flexShrink: 0 }}>
                          {item.hint}
                        </span>
                      </button>
                    </React.Fragment>
                  );
                })
              )}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
