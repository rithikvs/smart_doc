import React, { useState } from 'react';
import { CheckCircle2, KeyRound, Link2, Loader2, AlertCircle } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';

export function AccountSecurityPanel({ onToast }) {
  const {
    user,
    authActionLoading,
    linkPasswordToAccount,
    linkGoogleToAccount,
  } = useAuth();

  const [showLinkForm, setShowLinkForm] = useState(false);
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [localError, setLocalError] = useState('');
  const [localSuccess, setLocalSuccess] = useState('');

  if (!user) return null;

  const hasPassword = (user.providerIds || []).includes('password');
  const hasGoogle = (user.providerIds || []).includes('google.com');

  const handleLinkPassword = async (e) => {
    e.preventDefault();
    setLocalError('');
    setLocalSuccess('');

    const hasLength = newPassword.length >= 8;
    const hasLower = /[a-z]/.test(newPassword);
    const hasNumber = /\d/.test(newPassword);

    if (!hasLength || !hasLower || !hasNumber) {
      setLocalError('Password must be at least 8 characters and include lowercase letters and numbers.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setLocalError('Passwords do not match.');
      return;
    }

    const res = await linkPasswordToAccount(newPassword);
    if (res.ok) {
      setNewPassword('');
      setConfirmPassword('');
      setShowLinkForm(false);
      setLocalSuccess('Password sign-in linked! You can now sign in with either Google or Email & Password.');
      onToast?.('Email & password login enabled for your account.', 'success');
    } else if (res.error) {
      setLocalError(res.error);
    }
  };

  const handleLinkGoogle = async () => {
    setLocalError('');
    setLocalSuccess('');
    const res = await linkGoogleToAccount();
    if (res.ok) {
      setLocalSuccess('Google account connected cleanly.');
      onToast?.('Google account linked.', 'success');
    } else if (res.error) {
      setLocalError(res.error);
    }
  };

  return (
    <div style={{ paddingTop: 12, borderTop: '1px solid var(--border-subtle)', display: 'flex', flexDirection: 'column', gap: 10 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div>
          <div style={{ color: 'var(--text-primary)', fontWeight: 500, fontSize: 13.5 }}>Sign-In Methods</div>
          <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
            Manage connected login options for {user.email}
          </div>
        </div>
      </div>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
        <span className={`provider-status-pill ${hasGoogle ? 'linked' : ''}`}>
          {hasGoogle ? <CheckCircle2 size={12} /> : <Link2 size={12} />}
          <span>Google {hasGoogle ? 'Connected' : 'Not Connected'}</span>
        </span>
        <span className={`provider-status-pill ${hasPassword ? 'linked' : ''}`}>
          {hasPassword ? <CheckCircle2 size={12} /> : <KeyRound size={12} />}
          <span>Email/Password {hasPassword ? 'Connected' : 'Not Set'}</span>
        </span>
      </div>

      {localError && (
        <div className="login-error-banner" style={{ marginBottom: 0 }} role="alert">
          <AlertCircle size={14} style={{ flexShrink: 0, marginTop: 1 }} />
          <span>{localError}</span>
        </div>
      )}

      {localSuccess && (
        <div className="login-success-banner" style={{ marginBottom: 0 }} role="status">
          <CheckCircle2 size={14} style={{ flexShrink: 0, marginTop: 1 }} />
          <span>{localSuccess}</span>
        </div>
      )}

      {!hasPassword && !showLinkForm && (
        <button
          type="button"
          className="btn btn-secondary"
          style={{ alignSelf: 'flex-start', fontSize: 12.5 }}
          onClick={() => {
            setLocalError('');
            setLocalSuccess('');
            setShowLinkForm(true);
          }}
        >
          <KeyRound size={13} />
          <span>Add Password for Email Login</span>
        </button>
      )}

      {!hasPassword && showLinkForm && (
        <form onSubmit={handleLinkPassword} style={{ display: 'flex', flexDirection: 'column', gap: 8, padding: 10, borderRadius: 8, background: 'var(--bg-main)', border: '1px solid var(--border-subtle)' }}>
          <input
            type="password"
            name="new-password"
            autoComplete="new-password"
            className="auth-input"
            style={{ paddingLeft: 10, height: 36 }}
            placeholder="New password (8+ chars with number)"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            required
          />
          <input
            type="password"
            name="confirm-password"
            autoComplete="new-password"
            className="auth-input"
            style={{ paddingLeft: 10, height: 36 }}
            placeholder="Confirm new password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            required
          />
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="submit" className="btn btn-primary" style={{ fontSize: 12.5 }} disabled={authActionLoading}>
              {authActionLoading ? <Loader2 size={13} className="spin" /> : null}
              <span>Save & Link Password</span>
            </button>
            <button type="button" className="btn btn-ghost" style={{ fontSize: 12.5 }} onClick={() => setShowLinkForm(false)}>
              Cancel
            </button>
          </div>
        </form>
      )}

      {!hasGoogle && (
        <button
          type="button"
          className="btn btn-secondary"
          style={{ alignSelf: 'flex-start', fontSize: 12.5 }}
          onClick={handleLinkGoogle}
          disabled={authActionLoading}
        >
          <Link2 size={13} />
          <span>Connect Google Account</span>
        </button>
      )}
    </div>
  );
}
