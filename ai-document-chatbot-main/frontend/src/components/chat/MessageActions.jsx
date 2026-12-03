import React, { useState, useRef, useEffect } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Copy,
  Check,
  RefreshCw,
  ThumbsUp,
  ThumbsDown,
  FileText,
  MoreHorizontal,
  Clock,
  PanelRight,
  Trash2,
} from 'lucide-react';
import { Tooltip } from '../ui/Tooltip';

export function MessageActions({
  message,
  disabled,
  sourcesOpen,
  onCopy,
  onRegenerate,
  onLike,
  onDislike,
  onToggleSources,
  onOpenViewer,
  onDeleteMessage,
}) {
  const [copied, setCopied] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef(null);

  useEffect(() => {
    if (!menuOpen) return;
    const handleClickOutside = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [menuOpen]);

  const handleCopy = () => {
    onCopy?.(message.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="message-actions-bar">
      <div className="message-action-group" ref={menuRef}>
        <Tooltip content={copied ? 'Copied!' : 'Copy response'}>
          <motion.button
            type="button"
            whileTap={{ scale: 0.9 }}
            className="icon-btn"
            style={{ width: 28, height: 28 }}
            onClick={handleCopy}
            aria-label="Copy response"
          >
            <motion.span
              key={copied ? 'check' : 'copy'}
              initial={{ scale: 0.7, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              transition={{ duration: 0.15 }}
              style={{ display: 'inline-flex' }}
            >
              {copied ? <Check size={13} color="var(--success)" /> : <Copy size={13} />}
            </motion.span>
          </motion.button>
        </Tooltip>

        <Tooltip content="Regenerate response">
          <motion.button
            type="button"
            whileTap={{ scale: 0.9 }}
            className="icon-btn"
            style={{ width: 28, height: 28 }}
            onClick={onRegenerate}
            disabled={disabled}
            aria-label="Regenerate response"
          >
            <RefreshCw size={13} />
          </motion.button>
        </Tooltip>

        <Tooltip content="Helpful">
          <motion.button
            type="button"
            whileTap={{ scale: 1.18 }}
            transition={{ type: 'spring', stiffness: 450, damping: 18 }}
            className={`icon-btn ${message.liked ? 'active' : ''}`}
            style={{ width: 28, height: 28 }}
            onClick={onLike}
            aria-label="Mark helpful"
          >
            <ThumbsUp size={13} />
          </motion.button>
        </Tooltip>

        <Tooltip content="Not helpful">
          <motion.button
            type="button"
            whileTap={{ scale: 1.18 }}
            transition={{ type: 'spring', stiffness: 450, damping: 18 }}
            className={`icon-btn ${message.disliked ? 'active' : ''}`}
            style={{ width: 28, height: 28 }}
            onClick={onDislike}
            aria-label="Mark not helpful"
          >
            <ThumbsDown size={13} />
          </motion.button>
        </Tooltip>

        {message.sources && message.sources.length > 0 && (
          <Tooltip content={sourcesOpen ? 'Hide sources' : 'View sources'}>
            <motion.button
              type="button"
              whileTap={{ scale: 0.92 }}
              className={`icon-btn ${sourcesOpen ? 'active' : ''}`}
              style={{ width: 28, height: 28 }}
              onClick={onToggleSources}
              aria-label="View sources"
            >
              <FileText size={13} />
            </motion.button>
          </Tooltip>
        )}

        <div style={{ position: 'relative' }}>
          <Tooltip content="More options">
            <button
              type="button"
              className={`icon-btn ${menuOpen ? 'active' : ''}`}
              style={{ width: 28, height: 28 }}
              onClick={() => setMenuOpen((prev) => !prev)}
              aria-label="More options"
              aria-expanded={menuOpen}
            >
              <MoreHorizontal size={13} />
            </button>
          </Tooltip>

          <AnimatePresence>
            {menuOpen && (
              <motion.div
                className="more-menu-popover"
                initial={{ opacity: 0, y: -4, scale: 0.96 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: -4, scale: 0.96 }}
                transition={{ duration: 0.14 }}
              >
                <button
                  type="button"
                  className="more-menu-item"
                  onClick={() => {
                    handleCopy();
                    setMenuOpen(false);
                  }}
                >
                  <Copy size={13} />
                  <span>Copy Markdown</span>
                </button>
                {message.documentFilename && (
                  <button
                    type="button"
                    className="more-menu-item"
                    onClick={() => {
                      onOpenViewer?.(message.documentFilename);
                      setMenuOpen(false);
                    }}
                  >
                    <PanelRight size={13} />
                    <span>Open Source Document</span>
                  </button>
                )}
                <button
                  type="button"
                  className="more-menu-item danger"
                  onClick={() => {
                    onDeleteMessage?.(message.id);
                    setMenuOpen(false);
                  }}
                >
                  <Trash2 size={13} />
                  <span>Remove Message</span>
                </button>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>

      <div className="message-meta-info">
        {message.duration && (
          <span className="meta-chip">
            <Clock size={11} />
            <span>Generated in {message.duration}</span>
          </span>
        )}
        {message.timestamp && <span>{message.timestamp}</span>}
      </div>
    </div>
  );
}
