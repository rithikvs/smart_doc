import React, { useState, useEffect, useMemo } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  Mail,
  User,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { API_CONFIG_ERROR, IS_API_URL_CONFIGURED } from '../services/api';
import { useTheme } from '../hooks/useTheme';
import { AazhiLogo } from '../assets/AazhiLogo';
import { ThemeToggle } from '../components/ui/ThemeToggle';

function GoogleGIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
      />
    </svg>
  );
}

function evaluatePasswordStrength(password) {
  const checks = {
    length: password.length >= 8,
    upper: /[A-Z]/.test(password),
    lower: /[a-z]/.test(password),
    number: /\d/.test(password),
  };
  const score = Object.values(checks).filter(Boolean).length;
  const label = score <= 1 ? 'Weak' : score <= 2 ? 'Fair' : score === 3 ? 'Good' : 'Strong';
  return { checks, score, label, isStrongEnough: checks.length && checks.lower && checks.number };
}

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function LoginPage({ initialMode = 'login' }) {
  const {
    user,
    loading,
    authActionLoading,
    authError,
    clearAuthError,
    loginWithGoogle,
    loginWithEmail,
    registerWithEmail,
    sendPasswordReset,
    isFirebaseConfigured,
  } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();
  const navigate = useNavigate();

  const [mode, setMode] = useState(initialMode);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [formError, setFormError] = useState('');
  const [resetSuccess, setResetSuccess] = useState(false);

  useEffect(() => {
    setMode(initialMode);
  }, [initialMode]);

  useEffect(() => {
    clearAuthError();
    setFormError('');
    setResetSuccess(false);
  }, [mode, clearAuthError]);

  const strength = useMemo(() => evaluatePasswordStrength(password), [password]);

  if (!loading && user) {
    const redirectTo = location.state?.from?.pathname || '/';
    return <Navigate to={redirectTo} replace />;
  }

  const switchMode = (nextMode) => {
    clearAuthError();
    setFormError('');
    setResetSuccess(false);
    setPassword('');
    setConfirmPassword('');
    setShowPassword(false);
    setShowConfirmPassword(false);
    setMode(nextMode);
    if (nextMode === 'login') navigate('/login', { replace: true });
    if (nextMode === 'signup') navigate('/signup', { replace: true });
    if (nextMode === 'forgot') navigate('/forgot-password', { replace: true });
  };

  const handleLoginSubmit = async (e) => {
    e.preventDefault();
    clearAuthError();
    setFormError('');

    if (!EMAIL_REGEX.test(email.trim())) {
      setFormError('Please enter a valid email address.');
      return;
    }
    if (!password) {
      setFormError('Please enter your password.');
      return;
    }
    await loginWithEmail({ email, password });
  };

  const handleSignupSubmit = async (e) => {
    e.preventDefault();
    clearAuthError();
    setFormError('');

    if (fullName.trim().length < 2) {
      setFormError('Please enter your full name.');
      return;
    }
    if (!EMAIL_REGEX.test(email.trim())) {
      setFormError('Please enter a valid email address.');
      return;
    }
    if (!strength.isStrongEnough) {
      setFormError('Password must be at least 8 characters and include lowercase letters and numbers.');
      return;
    }
    if (password !== confirmPassword) {
      setFormError('Passwords do not match.');
      return;
    }

    await registerWithEmail({ fullName, email, password });
  };

  const handleForgotSubmit = async (e) => {
    e.preventDefault();
    clearAuthError();
    setFormError('');
    setResetSuccess(false);

    if (!EMAIL_REGEX.test(email.trim())) {
      setFormError('Please enter a valid email address.');
      return;
    }

    const res = await sendPasswordReset(email);
    if (res.ok) {
      setResetSuccess(true);
    }
  };

  const displayError = formError || authError;

  const headingText =
    mode === 'signup'
      ? 'Create Your Account'
      : mode === 'forgot'
        ? 'Reset Your Password'
        : 'Welcome Back';

  const subtitleText =
    mode === 'signup'
      ? 'Create a secure Aazhi AI account to store documents and conversations across devices.'
      : mode === 'forgot'
        ? 'Enter your account email address and we will send you a password reset link.'
        : 'Sign in to access your private document vault, Gemini citations, and saved chats.';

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
          aria-labelledby="login-heading"
        >
          <div className="login-logo-hero">
            <div className="login-logo-halo" aria-hidden="true" />
            <div className="login-logo-badge">
              <AazhiLogo size={32} />
            </div>
          </div>

          <h1 id="login-heading" className="login-title">
            {headingText}
          </h1>
          <p className="login-subtitle">{subtitleText}</p>

          {!IS_API_URL_CONFIGURED && (
            <div className="login-error-banner" role="alert">
              <AlertCircle size={15} style={{ flexShrink: 0, marginTop: 1 }} />
              <span>{API_CONFIG_ERROR}</span>
            </div>
          )}

          {!isFirebaseConfigured && (
            <div className="login-error-banner" role="alert">
              <AlertCircle size={15} style={{ flexShrink: 0, marginTop: 1 }} />
              <span>
                Firebase frontend environment variables are missing. Configure <code>REACT_APP_FIREBASE_*</code> to enable authentication.
              </span>
            </div>
          )}

          {displayError && (
            <div className="login-error-banner" role="alert">
              <AlertCircle size={15} style={{ flexShrink: 0, marginTop: 1 }} />
              <span>{displayError}</span>
            </div>
          )}

          {resetSuccess && mode === 'forgot' && (
            <div className="login-success-banner" role="status">
              <CheckCircle2 size={15} style={{ flexShrink: 0, marginTop: 1 }} />
              <span>
                If an account exists for <strong>{email.trim()}</strong>, a password reset link has been sent. Please check your inbox and spam folder.
              </span>
            </div>
          )}

          <AnimatePresence mode="wait" initial={false}>
            {mode === 'login' && (
              <motion.form
                key="login-form"
                className="auth-form"
                onSubmit={handleLoginSubmit}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.16 }}
                noValidate
              >
                <div className="auth-field">
                  <label htmlFor="login-email" className="auth-label">
                    Email
                  </label>
                  <div className="auth-input-wrap">
                    <Mail size={15} className="auth-input-icon" />
                    <input
                      id="login-email"
                      name="email"
                      type="email"
                      autoComplete="email"
                      className="auth-input"
                      placeholder="you@example.com"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div className="auth-field">
                  <div className="auth-label-row">
                    <label htmlFor="login-password" className="auth-label">
                      Password
                    </label>
                    <button
                      type="button"
                      className="auth-text-link"
                      onClick={() => switchMode('forgot')}
                    >
                      Forgot Password?
                    </button>
                  </div>
                  <div className="auth-input-wrap">
                    <Lock size={15} className="auth-input-icon" />
                    <input
                      id="login-password"
                      name="password"
                      type={showPassword ? 'text' : 'password'}
                      autoComplete="current-password"
                      className="auth-input has-toggle"
                      placeholder="Enter your password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      required
                    />
                    <button
                      type="button"
                      className="auth-visibility-btn"
                      onClick={() => setShowPassword((s) => !s)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    >
                      {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                </div>

                <button
                  type="submit"
                  className="auth-submit-btn"
                  disabled={loading || authActionLoading || !isFirebaseConfigured}
                >
                  {authActionLoading || loading ? (
                    <>
                      <Loader2 size={16} className="spin" />
                      <span>{loading ? 'Checking session...' : 'Logging in...'}</span>
                    </>
                  ) : (
                    <span>Log In</span>
                  )}
                </button>
              </motion.form>
            )}

            {mode === 'signup' && (
              <motion.form
                key="signup-form"
                className="auth-form"
                onSubmit={handleSignupSubmit}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.16 }}
                noValidate
              >
                <div className="auth-field">
                  <label htmlFor="signup-name" className="auth-label">
                    Full Name
                  </label>
                  <div className="auth-input-wrap">
                    <User size={15} className="auth-input-icon" />
                    <input
                      id="signup-name"
                      name="name"
                      type="text"
                      autoComplete="name"
                      className="auth-input"
                      placeholder="Alex Morgan"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div className="auth-field">
                  <label htmlFor="signup-email" className="auth-label">
                    Email
                  </label>
                  <div className="auth-input-wrap">
                    <Mail size={15} className="auth-input-icon" />
                    <input
                      id="signup-email"
                      name="email"
                      type="email"
                      autoComplete="email"
                      className="auth-input"
                      placeholder="you@example.com"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div className="auth-field">
                  <label htmlFor="signup-password" className="auth-label">
                    Password
                  </label>
                  <div className="auth-input-wrap">
                    <Lock size={15} className="auth-input-icon" />
                    <input
                      id="signup-password"
                      name="new-password"
                      type={showPassword ? 'text' : 'password'}
                      autoComplete="new-password"
                      className="auth-input has-toggle"
                      placeholder="At least 8 chars with numbers"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      required
                    />
                    <button
                      type="button"
                      className="auth-visibility-btn"
                      onClick={() => setShowPassword((s) => !s)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    >
                      {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                  {password.length > 0 && (
                    <div className="password-strength-row">
                      <div className="password-strength-bars">
                        {[1, 2, 3, 4].map((lvl) => (
                          <span
                            key={lvl}
                            className={`password-strength-bar ${strength.score >= lvl ? `level-${strength.score}` : ''}`}
                          />
                        ))}
                      </div>
                      <span className="password-strength-label">{strength.label}</span>
                    </div>
                  )}
                </div>

                <div className="auth-field">
                  <label htmlFor="signup-confirm" className="auth-label">
                    Confirm Password
                  </label>
                  <div className="auth-input-wrap">
                    <Lock size={15} className="auth-input-icon" />
                    <input
                      id="signup-confirm"
                      name="confirm-password"
                      type={showConfirmPassword ? 'text' : 'password'}
                      autoComplete="new-password"
                      className="auth-input has-toggle"
                      placeholder="Re-enter your password"
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      required
                    />
                    <button
                      type="button"
                      className="auth-visibility-btn"
                      onClick={() => setShowConfirmPassword((s) => !s)}
                      aria-label={showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'}
                    >
                      {showConfirmPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                </div>

                <button
                  type="submit"
                  className="auth-submit-btn"
                  disabled={loading || authActionLoading || !isFirebaseConfigured}
                >
                  {authActionLoading ? (
                    <>
                      <Loader2 size={16} className="spin" />
                      <span>Creating Account...</span>
                    </>
                  ) : (
                    <span>Create Account</span>
                  )}
                </button>
              </motion.form>
            )}

            {mode === 'forgot' && (
              <motion.form
                key="forgot-form"
                className="auth-form"
                onSubmit={handleForgotSubmit}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.16 }}
                noValidate
              >
                <div className="auth-field">
                  <label htmlFor="forgot-email" className="auth-label">
                    Email Address
                  </label>
                  <div className="auth-input-wrap">
                    <Mail size={15} className="auth-input-icon" />
                    <input
                      id="forgot-email"
                      name="email"
                      type="email"
                      autoComplete="email"
                      className="auth-input"
                      placeholder="you@example.com"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <button
                  type="submit"
                  className="auth-submit-btn"
                  disabled={authActionLoading || !isFirebaseConfigured}
                >
                  {authActionLoading ? (
                    <>
                      <Loader2 size={16} className="spin" />
                      <span>Sending Reset Link...</span>
                    </>
                  ) : (
                    <span>Send Reset Link</span>
                  )}
                </button>

                <button
                  type="button"
                  className="btn btn-ghost"
                  style={{ width: '100%', marginTop: 2 }}
                  onClick={() => switchMode('login')}
                >
                  <ArrowLeft size={14} />
                  <span>Back to Login</span>
                </button>
              </motion.form>
            )}
          </AnimatePresence>

          {mode !== 'forgot' && (
            <>
              <div className="auth-divider">
                <span>Or continue with Google</span>
              </div>

              <button
                type="button"
                className="google-signin-btn"
                onClick={loginWithGoogle}
                disabled={loading || authActionLoading || !isFirebaseConfigured}
              >
                <GoogleGIcon />
                <span>Continue with Google</span>
              </button>

              <p className="login-footnote">
                {mode === 'login' ? (
                  <>
                    Don&apos;t have an account?{' '}
                    <button
                      type="button"
                      className="auth-switch-btn"
                      onClick={() => switchMode('signup')}
                    >
                      Sign Up
                    </button>
                  </>
                ) : (
                  <>
                    Already have an account?{' '}
                    <button
                      type="button"
                      className="auth-switch-btn"
                      onClick={() => switchMode('login')}
                    >
                      Log In
                    </button>
                  </>
                )}
              </p>
            </>
          )}
        </motion.section>
      </main>
    </div>
  );
}
