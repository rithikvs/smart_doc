import React from 'react';
import { useAppContext } from '../context/AppContext';
import { AppShell } from '../components/layout/AppShell';

export function WorkspacePage() {
  const {
    theme,
    toggleTheme,
    chat,
    docs,
    toasts,
    showToast,
    dismissToast,
    commandPaletteOpen,
    setCommandPaletteOpen,
  } = useAppContext();

  return (
    <AppShell
      theme={theme}
      onToggleTheme={toggleTheme}
      chat={chat}
      docs={docs}
      toasts={toasts}
      onToast={showToast}
      onDismissToast={dismissToast}
      commandPaletteOpen={commandPaletteOpen}
      setCommandPaletteOpen={setCommandPaletteOpen}
    />
  );
}
