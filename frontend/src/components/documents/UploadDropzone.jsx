import React from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { FileUp } from 'lucide-react';

export function UploadDropzone({ isDragging }) {
  return (
    <AnimatePresence>
      {isDragging && (
        <motion.div
          className="drop-overlay"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.16 }}
          aria-hidden={!isDragging}
        >
          <motion.div
            className="drop-overlay-box"
            initial={{ scale: 0.94, y: 8 }}
            animate={{ scale: 1, y: 0 }}
            exit={{ scale: 0.96, y: 6 }}
            transition={{ type: 'spring', stiffness: 300, damping: 28 }}
          >
            <motion.div
              className="drop-overlay-icon"
              animate={{ y: [0, -5, 0] }}
              transition={{ duration: 1.8, repeat: Infinity, ease: 'easeInOut' }}
            >
              <FileUp size={24} />
            </motion.div>
            <h2 style={{ fontSize: 18, fontWeight: 600, color: 'var(--text-primary)' }}>
              Drop PDF or images here.
            </h2>
            <p style={{ fontSize: 13.5, color: 'var(--text-secondary)' }}>
              Supports multi-file upload for PDF, DOCX, TXT, CSV, and JPG, JPEG, PNG, WEBP images (up to 20 MB).
            </p>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
