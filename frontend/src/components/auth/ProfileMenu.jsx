import React, { useState, useRef, useEffect } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { LogOut, Settings, ChevronDown } from 'lucide-react';

export function ProfileMenu({ user, onLogout, onOpenSettings }) {
  const [open, setOpen] = useState(false);
  const [imgError, setImgError] = useState(false);
  const menuRef = useRef(null);

  useEffect(() => {
    setImgError(false);
  }, [user?.photoURL]);

  useEffect(() => {
    if (!open) return undefined;

    const handleOutsideClick = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    const handleEsc = (e) => {
      if (e.key === 'Escape') setOpen(false);
    };

    document.addEventListener('mousedown', handleOutsideClick);
    document.addEventListener('keydown', handleEsc);
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick);
      document.removeEventListener('keydown', handleEsc);
    };
  }, [open]);

  if (!user) return null;

  const displayName = user.displayName || user.email?.split('@')[0] || 'User';
  const initials = displayName
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || '')
    .join('') || 'U';

  const renderAvatar = (size = 28) => {
    if (user.photoURL && !imgError) {
      return (
        <img
          src={user.photoURL}
          alt={displayName}
          className="profile-avatar-img"
          style={{ width: size, height: size }}
          referrerPolicy="no-referrer"
          onError={() => setImgError(true)}
        />
      );
    }
    return (
      <span
        className="profile-avatar-fallback"
        style={{ width: size, height: size, fontSize: Math.max(11, Math.round(size * 0.4)) }}
      >
        {initials}
      </span>
    );
  };

  return (
    <div className="profile-menu-wrap" ref={menuRef}>
      <button
        type="button"
        className={`profile-trigger-btn ${open ? 'open' : ''}`}
        onClick={() => setOpen((prev) => !prev)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Account profile menu"
      >
        {renderAvatar(26)}
        <span className="profile-trigger-name">{displayName}</span>
        <ChevronDown size={13} className="profile-trigger-chevron" />
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            className="profile-dropdown"
            role="menu"
            initial={{ opacity: 0, y: 6, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 4, scale: 0.97 }}
            transition={{ duration: 0.16, ease: [0.22, 1, 0.36, 1] }}
          >
            <div className="profile-dropdown-header">
              {renderAvatar(38)}
              <div className="profile-dropdown-meta">
                <div className="profile-dropdown-name">{displayName}</div>
                <div className="profile-dropdown-email">{user.email}</div>
              </div>
            </div>

            <div className="profile-dropdown-divider" />

            {onOpenSettings && (
              <button
                type="button"
                className="profile-dropdown-item"
                role="menuitem"
                onClick={() => {
                  setOpen(false);
                  onOpenSettings();
                }}
              >
                <Settings size={14} />
                <span>Account &amp; Settings</span>
              </button>
            )}

            <button
              type="button"
              className="profile-dropdown-item danger"
              role="menuitem"
              onClick={() => {
                setOpen(false);
                onLogout?.();
              }}
            >
              <LogOut size={14} />
              <span>Log out</span>
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
