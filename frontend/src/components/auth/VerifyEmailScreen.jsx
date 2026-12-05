import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { MailCheck, RefreshCw, LogOut, AlertCircle, CheckCircle2, Loader2 } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useTheme } from '../../hooks/useTheme';
import { AazhiLogo } from '../../assets/AazhiLogo';
import { ThemeToggle } from '../ui/ThemeToggle';

export function VerifyEmailScreen() {
  const {
    user,
    authActionLoading,
    authError,
    clearAuthError,
    resendVerificationEmail,
    refreshVerificationStatus,
    logout,
  } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [infoMsg, setInfoMsg] = useState('');
  const [warnMsg, setWarnMsg] = useState('');

  const handleCheckVerified = async () => {
    clearAuthError();
    setInfoMsg('');
    setWarnMsg('');
    const verified = await refreshVerificationStatus();
    if (!verified) {
      setWarnMsg('Your email is still unverified. Open the verification email in your inbox (check Spam too) and click the link first.');
    }
  };

  const handleResend = async () => {
    clearAuthError();
    setInfoMsg('');
    setWarnMsg('');
    const res = await resendVerificationEmail();
    if (res.ok) {
      setInfoMsg(`Verification link sent to ${user?.email}. Please check your inbox.`);
    }
  };

  return (
    <div className="login-page">
      <div className="auth-ambient-glow" aria-hidden="true" />
      <div className="login-grid-backdrop" aria-hidden="true" />

      <div className="login-topbar">
        <div className="brand-wrap">
          <div className="brand-mark">
            <AazhiLogo size={20} />
          </div>
          <span className="brand-name">Aazhi AI</span>
        </div>
        <ThemeToggle theme={theme} onToggle={toggleTheme} compact />
      </div>

      <main className="login-main">
        <motion.section
          className="login-card"
          initial={{ opacity: 0, y: 14, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ type: 'spring', stiffness: 280, damping: 28 }}
          aria-labelledby="verify-heading"
        >
          <div className="login-logo-hero">
            <div className="login-logo-halo" aria-hidden="true" />
            <div className="login-logo-badge">
              <MailCheck size={24} />
            </div>
          </div>

          <h1 id="verify-heading" className="login-title">
            Verify Your Email
          </h1>
          <p className="login-subtitle">
            We sent a verification link to <strong>{user?.email}</strong>. Verify your email before accessing documents and AI chat.
          </p>

          {(authError || warnMsg) && (
            <div className="login-error-banner" role="alert">
              <AlertCircle size={15} style={{ flexShrink: 0, marginTop: 1 }} />
              <span>{authError || warnMsg}</span>
            </div>
          )}

          {infoMsg && (
            <div className="login-success-banner" role="status">
              <CheckCircle2 size={15} style={{ flexShrink: 0, marginTop: 1 }} />
              <span>{infoMsg}</span>
            </div>
          )}

          <div style={{ width: '100%', display: 'flex', flexDirection: 'column', gap: 10 }}>
            <button
              type="button"
              className="auth-submit-btn"
              onClick={handleCheckVerified}
              disabled={authActionLoading}
            >
              {authActionLoading ? (
                <>
                  <Loader2 size={16} className="spin" />
                  <span>Checking verification...</span>
                </>
              ) : (
                <>
                  <RefreshCw size={15} />
                  <span>I&apos;ve Verified My Email</span>
                </>
              )}
            </button>

            <button
              type="button"
              className="google-signin-btn"
              onClick={handleResend}
              disabled={authActionLoading}
            >
              <span>Resend Verification Email</span>
            </button>

            <button
              type="button"
              className="btn btn-ghost"
              style={{ marginTop: 4 }}
              onClick={logout}
              disabled={authActionLoading}
            >
              <LogOut size={14} />
              <span>Use a Different Account</span>
            </button>
          </div>
        </motion.section>
      </main>
    </div>
  );
}
