import React from 'react';
import { motion } from 'framer-motion';
import { AIOrb } from './AIOrb';

export function ThinkingIndicator({ elapsedTimer }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -4 }}
      transition={{ duration: 0.2 }}
      className="chat-message-row assistant"
      role="status"
      aria-live="polite"
    >
      <div style={{ paddingTop: 2 }}>
        <AIOrb state="generating" size="sm" />
      </div>
      <div className="message-col">
        <div className="thinking-card">
          <div className="thinking-shimmer" />
          <div className="thinking-dots" aria-hidden="true">
            <span />
            <span />
            <span />
          </div>
          <span className="thinking-status">Analyzing your request...</span>
          <span className="thinking-timer">{elapsedTimer}s</span>
        </div>
      </div>
    </motion.div>
  );
}
