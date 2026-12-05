import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Loader2 } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { AazhiLogo } from '../../assets/AazhiLogo';
import { VerifyEmailScreen } from './VerifyEmailScreen';

export function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="auth-loading-screen" role="status" aria-label="Checking session">
        <div className="auth-ambient-glow" aria-hidden="true" />
        <motion.div
          className="auth-loading-card"
          initial={{ opacity: 0, scale: 0.94 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
        >
          <div className="brand-mark" style={{ width: 46, height: 46, borderRadius: 13 }}>
            <AazhiLogo size={28} />
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: 'var(--text-secondary)', fontSize: 13.5 }}>
            <Loader2 size={15} className="spin" style={{ color: 'var(--accent-primary)' }} />
            <span>Restoring your Aazhi AI workspace...</span>
          </div>
        </motion.div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (!user.emailVerified) {
    return <VerifyEmailScreen />;
  }

  return children;
}
