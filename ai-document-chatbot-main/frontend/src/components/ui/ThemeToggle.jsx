import React from 'react';
import { motion } from 'framer-motion';
import { Sun, Moon } from 'lucide-react';
import { Tooltip } from './Tooltip';

export function ThemeToggle({ theme, onToggle, compact = false }) {
  const isDark = theme === 'dark';

  return (
    <Tooltip content={isDark ? 'Switch to Light theme' : 'Switch to Dark theme'}>
      <button
        type="button"
        className={compact ? 'icon-btn' : 'btn btn-secondary'}
        onClick={onToggle}
        aria-label={isDark ? 'Switch to Light theme' : 'Switch to Dark theme'}
      >
        <motion.span
          key={theme}
          initial={{ rotate: -40, opacity: 0, scale: 0.7 }}
          animate={{ rotate: 0, opacity: 1, scale: 1 }}
          transition={{ duration: 0.22 }}
          style={{ display: 'inline-flex', alignItems: 'center' }}
        >
          {isDark ? <Sun size={15} /> : <Moon size={15} />}
        </motion.span>
        {!compact && <span>{isDark ? 'Light' : 'Dark'}</span>}
      </button>
    </Tooltip>
  );
}
