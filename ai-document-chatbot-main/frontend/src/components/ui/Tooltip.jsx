import React, { useState, useRef } from 'react';
import { AnimatePresence, motion } from 'framer-motion';

export function Tooltip({ content, side = 'top', children, disabled = false }) {
  const [visible, setVisible] = useState(false);
  const [coords, setCoords] = useState({ top: 0, left: 0 });
  const wrapRef = useRef(null);

  if (!content || disabled) {
    return children;
  }

  const updatePos = () => {
    if (!wrapRef.current) return;
    const rect = wrapRef.current.getBoundingClientRect();
    if (side === 'right') {
      setCoords({
        top: rect.top + rect.height / 2,
        left: rect.right + 10,
      });
    } else if (side === 'bottom') {
      setCoords({
        top: rect.bottom + 8,
        left: rect.left + rect.width / 2,
      });
    } else {
      setCoords({
        top: rect.top - 8,
        left: rect.left + rect.width / 2,
      });
    }
  };

  const getTransform = () => {
    if (side === 'right') return 'translate(0, -50%)';
    if (side === 'bottom') return 'translate(-50%, 0)';
    return 'translate(-50%, -100%)';
  };

  return (
    <span
      ref={wrapRef}
      className="tooltip-wrap"
      onMouseEnter={() => {
        updatePos();
        setVisible(true);
      }}
      onMouseLeave={() => setVisible(false)}
      onFocus={() => {
        updatePos();
        setVisible(true);
      }}
      onBlur={() => setVisible(false)}
    >
      {children}
      <AnimatePresence>
        {visible && (
          <motion.span
            role="tooltip"
            className="tooltip-bubble"
            style={{
              top: coords.top,
              left: coords.left,
              transform: getTransform(),
            }}
            initial={{ opacity: 0, scale: 0.94 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.94 }}
            transition={{ duration: 0.14 }}
          >
            {content}
          </motion.span>
        )}
      </AnimatePresence>
    </span>
  );
}
