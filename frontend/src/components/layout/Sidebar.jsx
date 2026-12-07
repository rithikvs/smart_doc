import React, { useState, useRef } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Plus,
  Upload,
  Search,
  MessageSquare,
  Pencil,
  Trash2,
  Settings,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from 'lucide-react';
import { AazhiLogo } from '../../assets/AazhiLogo';
import { DocumentList } from '../documents/DocumentList';
import { Tooltip } from '../ui/Tooltip';

export function Sidebar({
  collapsed,
  onToggleCollapse,
  conversations,
  activeConvId,
  onSelectConversation,
  onNewChat,
  onRenameConversation,
  onDeleteConversation,
  documents,
  activeDocument,
  isProcessingFilename,
  onSelectDocument,
  onRenameDocument,
  onDownloadDocument,
  onRetryDocument,
  onRequestDeleteDocument,
  onRequestClearAllDocs,
  onUploadClick,
  searchQuery,
  onSearchChange,
  onOpenSettings,
  isMobile = false,
}) {
  const [searchFocused, setSearchFocused] = useState(false);
  const [editingConvId, setEditingConvId] = useState(null);
  const [editingTitle, setEditingTitle] = useState('');
  const searchInputRef = useRef(null);

  const filteredConversations = conversations.filter((c) =>
    c.title.toLowerCase().includes(searchQuery.toLowerCase())
  );
  const filteredDocuments = documents.filter((d) =>
    d.filename.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const handleCollapsedSearch = () => {
    if (collapsed && !isMobile) {
      onToggleCollapse?.();
      setTimeout(() => searchInputRef.current?.focus(), 220);
    }
  };

  const startRename = (conv) => {
    setEditingConvId(conv.id);
    setEditingTitle(conv.title);
  };

  const commitRename = async (conv) => {
    const trimmed = editingTitle.trim();
    setEditingConvId(null);
    if (!trimmed || trimmed === conv.title) return;
    await onRenameConversation?.(conv.id, trimmed);
  };

  const cancelRename = () => {
    setEditingConvId(null);
    setEditingTitle('');
  };

  return (
    <motion.aside
      className={`sidebar ${collapsed && !isMobile ? 'collapsed' : ''} ${isMobile ? '' : 'sidebar-desktop'}`}
      initial={isMobile ? false : { x: -16, opacity: 0 }}
      animate={{
        x: 0,
        opacity: 1,
        width: isMobile ? 276 : collapsed ? 68 : 270,
      }}
      transition={{
        width: { duration: 0.32, ease: [0.22, 1, 0.36, 1] },
        x: { duration: 0.35, ease: [0.22, 1, 0.36, 1] },
        opacity: { duration: 0.3 },
      }}
      aria-label="Workspace navigation"
    >
      <div className="sidebar-top">
        <motion.div
          className="brand-wrap"
          initial={{ opacity: 0, scale: 0.92 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
        >
          <div className="brand-glow" />
          <div className="brand-mark">
            <AazhiLogo size={20} />
          </div>
          {(!collapsed || isMobile) && <span className="brand-name">Aazhi AI</span>}
        </motion.div>

        {!isMobile && !collapsed && (
          <Tooltip content="Collapse sidebar" side="right">
            <button type="button" className="icon-btn" onClick={onToggleCollapse} aria-label="Collapse sidebar">
              <PanelLeftClose size={16} />
            </button>
          </Tooltip>
        )}
      </div>

      <div className="sidebar-actions">
        {collapsed && !isMobile ? (
          <>
            <Tooltip content="New chat" side="right">
              <button type="button" className="btn btn-primary" style={{ width: 40, height: 36, padding: 0 }} onClick={onNewChat} aria-label="New chat">
                <Plus size={16} />
              </button>
            </Tooltip>
            <Tooltip content="Upload document" side="right">
              <button type="button" className="btn btn-secondary" style={{ width: 40, height: 36, padding: 0 }} onClick={onUploadClick} aria-label="Upload document">
                <Upload size={15} />
              </button>
            </Tooltip>
            <Tooltip content="Search" side="right">
              <button type="button" className="icon-btn" style={{ width: 40, height: 34 }} onClick={handleCollapsedSearch} aria-label="Search chats and documents">
                <Search size={15} />
              </button>
            </Tooltip>
          </>
        ) : (
          <>
            <button type="button" className="btn btn-primary" onClick={onNewChat}>
              <Plus size={15} />
              <span>New Chat</span>
            </button>
            <button type="button" className="btn btn-secondary" onClick={onUploadClick}>
              <Upload size={14} />
              <span>Upload Document</span>
            </button>
          </>
        )}
      </div>

      {(!collapsed || isMobile) && (
        <motion.div className="sidebar-search-wrap" animate={{ scale: searchFocused ? 1.01 : 1 }} transition={{ duration: 0.15 }}>
          <div className="search-field">
            <Search size={13} className="search-field-icon" />
            <input
              ref={searchInputRef}
              type="text"
              className="search-field-input"
              placeholder="Search chats & docs..."
              value={searchQuery}
              onFocus={() => setSearchFocused(true)}
              onBlur={() => setSearchFocused(false)}
              onChange={(e) => onSearchChange(e.target.value)}
              aria-label="Search conversations and documents"
            />
            {searchQuery && (
              <button type="button" className="search-clear-btn" onClick={() => onSearchChange('')} aria-label="Clear search">
                <X size={12} />
              </button>
            )}
          </div>
        </motion.div>
      )}

      <div className="sidebar-scroll">
        <div>
          {(!collapsed || isMobile) && (
            <div className="sidebar-section-header">
              <div className="sidebar-section-left">
                <span>Conversations</span>
                <span className="sidebar-count">{filteredConversations.length}</span>
              </div>
            </div>
          )}

          <div className="nav-list">
            {filteredConversations.length === 0 && (!collapsed || isMobile) ? (
              <div className="sidebar-empty">No conversations yet</div>
            ) : (
              <AnimatePresence initial={false}>
                {filteredConversations.map((conv) => {
                  const isActive = conv.id === activeConvId;
                  const isEditing = editingConvId === conv.id;
                  const node = (
                    <motion.div
                      key={conv.id}
                      layout
                      initial={{ opacity: 0, x: -8 }}
                      animate={{ opacity: 1, x: 0 }}
                      exit={{ opacity: 0, x: -12, height: 0, marginBottom: 0 }}
                      transition={{ duration: 0.2 }}
                      className={`nav-item ${isActive ? 'active' : ''}`}
                      onClick={() => {
                        if (!isEditing) onSelectConversation(conv.id);
                      }}
                      role="button"
                      tabIndex={0}
                      onKeyDown={(e) => {
                        if (!isEditing && (e.key === 'Enter' || e.key === ' ')) {
                          e.preventDefault();
                          onSelectConversation(conv.id);
                        }
                      }}
                      aria-label={`Open conversation ${conv.title}`}
                    >
                      {isActive ? (
                        <motion.div
                          layoutId={isMobile ? 'activeConvBgMobile' : 'activeConvBg'}
                          className="nav-item-bg"
                          transition={{ type: 'spring', stiffness: 320, damping: 30 }}
                        />
                      ) : (
                        <div className="nav-item-hover-bg" />
                      )}

                      {isActive && <div className="nav-item-active-bar" />}

                      <div className="nav-item-content" style={collapsed && !isMobile ? { justifyContent: 'center' } : undefined}>
                        <MessageSquare size={14} className="nav-item-icon" />
                        {(!collapsed || isMobile) && (
                          <div className="nav-item-meta">
                            {isEditing ? (
                              <input
                                type="text"
                                className="nav-item-rename-input"
                                value={editingTitle}
                                autoFocus
                                onClick={(e) => e.stopPropagation()}
                                onChange={(e) => setEditingTitle(e.target.value)}
                                onBlur={() => commitRename(conv)}
                                onKeyDown={(e) => {
                                  e.stopPropagation();
                                  if (e.key === 'Enter') {
                                    e.preventDefault();
                                    commitRename(conv);
                                  } else if (e.key === 'Escape') {
                                    e.preventDefault();
                                    cancelRename();
                                  }
                                }}
                                aria-label="Rename conversation title"
                              />
                            ) : (
                              <>
                                <span className="nav-item-title">{conv.title}</span>
                                <span className="nav-item-sub">{conv.date}</span>
                              </>
                            )}
                          </div>
                        )}
                      </div>

                      {(!collapsed || isMobile) && !isEditing && (
                        <div className="nav-item-actions">
                          {onRenameConversation && (
                            <button
                              type="button"
                              className="nav-item-edit"
                              aria-label={`Rename conversation ${conv.title}`}
                              onClick={(e) => {
                                e.stopPropagation();
                                startRename(conv);
                              }}
                            >
                              <Pencil size={12} />
                            </button>
                          )}
                          <button
                            type="button"
                            className="nav-item-delete"
                            aria-label={`Delete conversation ${conv.title}`}
                            onClick={(e) => {
                              e.stopPropagation();
                              onDeleteConversation(conv);
                            }}
                          >
                            <Trash2 size={12} />
                          </button>
                        </div>
                      )}
                    </motion.div>
                  );

                  if (collapsed && !isMobile) {
                    return (
                      <Tooltip key={conv.id} content={conv.title} side="right">
                        {node}
                      </Tooltip>
                    );
                  }
                  return node;
                })}
              </AnimatePresence>
            )}
          </div>
        </div>

        <DocumentList
          documents={filteredDocuments}
          activeDocument={activeDocument}
          collapsed={collapsed && !isMobile}
          isProcessingFilename={isProcessingFilename}
          onSelectDocument={onSelectDocument}
          onRenameDocument={onRenameDocument}
          onDownloadDocument={onDownloadDocument}
          onRetryDocument={onRetryDocument}
          onRequestDeleteDocument={onRequestDeleteDocument}
          onRequestClearAll={onRequestClearAllDocs}
        />
      </div>

      <div className="sidebar-footer">
        {collapsed && !isMobile ? (
          <>
            <Tooltip content="Expand sidebar" side="right">
              <button type="button" className="icon-btn" onClick={onToggleCollapse} aria-label="Expand sidebar">
                <PanelLeftOpen size={16} />
              </button>
            </Tooltip>
            <Tooltip content="Settings" side="right">
              <button type="button" className="icon-btn" onClick={onOpenSettings} aria-label="Open workspace settings">
                <Settings size={15} />
              </button>
            </Tooltip>
          </>
        ) : (
          <button type="button" className="btn btn-ghost" style={{ width: '100%', justifyContent: 'flex-start' }} onClick={onOpenSettings}>
            <Settings size={15} />
            <span>Settings</span>
          </button>
        )}
      </div>
    </motion.aside>
  );
}
