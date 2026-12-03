import React from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  Info,
  Loader2,
  X,
} from 'lucide-react';

const ICON_MAP = {
  success: { Icon: CheckCircle2, color: 'var(--success)' },
  error: { Icon: AlertCircle, color: 'var(--error)' },
  warning: { Icon: AlertTriangle, color: 'var(--warning)' },
  info: { Icon: Info, color: 'var(--info)' },
  loading: { Icon: Loader2, color: 'var(--accent-primary)' },
};

export function ToastStack({ toasts, onDismiss }) {
  return (
    <div className="toast-stack" aria-live="polite" aria-atomic="true">
      <AnimatePresence initial={false}>
        {toasts.map((toast) => {
          const { Icon, color } = ICON_MAP[toast.type] || ICON_MAP.info;
          return (
            <motion.div
              key={toast.id}
              layout
              initial={{ opacity: 0, y: 18, scale: 0.95 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 10, scale: 0.95 }}
              transition={{ type: 'spring', stiffness: 320, damping: 28 }}
              className={`toast-item ${toast.type}`}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px', minWidth: 0 }}>
                <Icon
                  size={16}
                  style={{
                    color,
                    flexShrink: 0,
                    animation: toast.type === 'loading' ? 'orbRotateSlow 1s linear infinite' : undefined,
                  }}
                />
                <span style={{ lineHeight: 1.4 }}>{toast.message}</span>
              </div>
              <button
                type="button"
                className="icon-btn"
                style={{ width: 24, height: 24 }}
                onClick={() => onDismiss(toast.id)}
                aria-label="Dismiss notification"
              >
                <X size={13} />
              </button>
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
}
