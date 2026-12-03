import React from 'react';
import { motion } from 'framer-motion';

export function Button({
  variant = 'secondary',
  className = '',
  children,
  disabled = false,
  onClick,
  type = 'button',
  ...props
}) {
  const variantClass = `btn btn-${variant}`;
  return (
    <motion.button
      type={type}
      whileTap={disabled ? undefined : { scale: 0.98 }}
      transition={{ duration: 0.12 }}
      className={`${variantClass} ${className}`.trim()}
      disabled={disabled}
      onClick={onClick}
      {...props}
    >
      {children}
    </motion.button>
  );
}
