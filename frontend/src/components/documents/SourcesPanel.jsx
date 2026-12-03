import React from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { FileCheck, ExternalLink } from 'lucide-react';

export function SourcesPanel({ isOpen, sources = [], documentFilename, onOpenDocument }) {
  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0, height: 0 }}
          animate={{ opacity: 1, height: 'auto' }}
          exit={{ opacity: 0, height: 0 }}
          transition={{ duration: 0.2 }}
          style={{ overflow: 'hidden' }}
        >
          <div className="sources-drawer">
            <div className="sources-drawer-header">
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                <FileCheck size={13} color="var(--success)" />
                <span>Retrieval Context</span>
              </span>
              {documentFilename && (
                <button
                  type="button"
                  className="btn btn-ghost"
                  style={{ padding: '2px 8px', fontSize: 11.5 }}
                  onClick={() => onOpenDocument?.(documentFilename)}
                >
                  <span>{documentFilename}</span>
                  <ExternalLink size={11} />
                </button>
              )}
            </div>
            <div>
              {sources.length > 0
                ? `Source scope: ${sources.join(', ')}${documentFilename ? ` (${documentFilename})` : ''}`
                : 'No external document chunks attached.'}
            </div>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
