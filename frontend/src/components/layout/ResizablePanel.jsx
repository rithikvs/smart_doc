import React, { useState, useRef, useEffect } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { useMediaQuery } from '../../hooks/useMediaQuery';

export function ResizablePanel({ isOpen, defaultWidth = 480, minWidth = 340, maxWidth = 760, children }) {
  const isMobile = useMediaQuery('(max-width: 768px)');
  const [width, setWidth] = useState(defaultWidth);
  const [dragging, setDragging] = useState(false);
  const startXRef = useRef(0);
  const startWidthRef = useRef(defaultWidth);

  useEffect(() => {
    if (!dragging) return;

    const handleMouseMove = (e) => {
      const delta = startXRef.current - e.clientX;
      const maxAllowed = Math.min(maxWidth, Math.floor(window.innerWidth * 0.65));
      const next = Math.max(minWidth, Math.min(maxAllowed, startWidthRef.current + delta));
      setWidth(next);
    };

    const handleMouseUp = () => setDragging(false);

    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseup', handleMouseUp);
    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
    };
  }, [dragging, minWidth, maxWidth]);

  const beginDrag = (e) => {
    e.preventDefault();
    startXRef.current = e.clientX;
    startWidthRef.current = width;
    setDragging(true);
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.aside
          className="resizable-panel-wrap tablet-overlay"
          initial={isMobile ? { x: '100%', opacity: 0.9 } : { width: 0, opacity: 0 }}
          animate={isMobile ? { x: 0, opacity: 1 } : { width, opacity: 1 }}
          exit={isMobile ? { x: '100%', opacity: 0.9 } : { width: 0, opacity: 0 }}
          transition={
            isMobile
              ? { type: 'spring', stiffness: 320, damping: 32 }
              : dragging
                ? { duration: 0 }
                : { type: 'spring', stiffness: 280, damping: 30, duration: 0.38 }
          }
          aria-label="Document viewer panel"
        >
          {!isMobile && (
            <div
              className={`resize-divider ${dragging ? 'dragging' : ''}`}
              onMouseDown={beginDrag}
              role="separator"
              aria-orientation="vertical"
              aria-label="Resize document viewer"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'ArrowLeft') setWidth((w) => Math.min(maxWidth, w + 24));
                if (e.key === 'ArrowRight') setWidth((w) => Math.max(minWidth, w - 24));
              }}
            />
          )}
          {children}
        </motion.aside>
      )}
    </AnimatePresence>
  );
}
