import React, { createContext, useContext, useState, useCallback, useRef } from 'react';
import { useTheme } from '../hooks/useTheme';
import { useChat } from '../hooks/useChat';
import { useDocuments } from '../hooks/useDocuments';
import { useKeyboardShortcuts } from '../hooks/useKeyboardShortcuts';

const AppContext = createContext(null);

export function AppProvider({ children }) {
  const { theme, toggleTheme } = useTheme();
  const [toasts, setToasts] = useState([]);
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const toastTimersRef = useRef({});

  const dismissToast = useCallback((id) => {
    if (toastTimersRef.current[id]) {
      clearTimeout(toastTimersRef.current[id]);
      delete toastTimersRef.current[id];
    }
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback(
    (message, type = 'info', duration = 3800) => {
      const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
      setToasts((prev) => [...prev.slice(-3), { id, message, type }]);
      if (duration > 0) {
        toastTimersRef.current[id] = setTimeout(() => {
          dismissToast(id);
        }, duration);
      }
      return id;
    },
    [dismissToast]
  );

  const chat = useChat({ onToast: showToast });
  const docs = useDocuments({
    onToast: showToast,
    onIndexedChatNotice: chat.addSystemNotice,
  });

  useKeyboardShortcuts({
    onOpenCommandPalette: () => setCommandPaletteOpen((open) => !open),
    onEscape: () => setCommandPaletteOpen(false),
  });

  return (
    <AppContext.Provider
      value={{
        theme,
        toggleTheme,
        chat,
        docs,
        toasts,
        showToast,
        dismissToast,
        commandPaletteOpen,
        setCommandPaletteOpen,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useAppContext() {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error('useAppContext must be used inside AppProvider');
  }
  return ctx;
}
