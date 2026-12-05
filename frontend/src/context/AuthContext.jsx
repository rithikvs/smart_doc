import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import {
  onAuthStateChanged,
  signInWithPopup,
  signInWithRedirect,
  getRedirectResult,
  signOut,
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  updateProfile,
  sendEmailVerification,
  sendPasswordResetEmail,
  EmailAuthProvider,
  linkWithCredential,
  linkWithPopup,
  reauthenticateWithPopup,
} from 'firebase/auth';
import { auth, googleProvider, isFirebaseConfigured } from '../config/firebase';
import api, { registerUnauthorizedHandler } from '../services/api';

const AuthContext = createContext(null);

function mapFirebaseUser(firebaseUser) {
  if (!firebaseUser) return null;
  const providerIds = (firebaseUser.providerData || [])
    .map((p) => p?.providerId)
    .filter(Boolean);

  return {
    uid: firebaseUser.uid,
    email: firebaseUser.email || '',
    displayName: firebaseUser.displayName || firebaseUser.email?.split('@')[0] || 'User',
    photoURL: firebaseUser.photoURL || '',
    emailVerified: Boolean(firebaseUser.emailVerified),
    providerIds,
  };
}

function formatFirebaseError(err) {
  const code = err?.code || '';
  switch (code) {
    case 'auth/popup-closed-by-user':
      return 'Sign-in window was closed before completing authentication.';
    case 'auth/cancelled-popup-request':
      return 'Another sign-in attempt is already in progress.';
    case 'auth/popup-blocked':
      return 'Popup was blocked by your browser. Redirecting to Google Sign-In...';
    case 'auth/network-request-failed':
      return 'Network error while connecting to Firebase Authentication. Check your connection.';
    case 'auth/unauthorized-domain':
      return 'This domain is not authorized in Firebase Authentication settings.';
    case 'auth/user-disabled':
      return 'This account has been disabled.';
    case 'auth/invalid-email':
      return 'Please enter a valid email address.';
    case 'auth/email-already-in-use':
      return 'An account with this email already exists. Please log in or reset your password.';
    case 'auth/weak-password':
      return 'Password is too weak. Use at least 8 characters with uppercase, lowercase, and numbers.';
    case 'auth/invalid-credential':
    case 'auth/wrong-password':
    case 'auth/user-not-found':
      return 'Invalid email or password. If you originally signed in with Google, use "Continue with Google".';
    case 'auth/too-many-requests':
      return 'Too many attempts detected. Please wait a moment or reset your password.';
    case 'auth/operation-not-allowed':
      return 'This sign-in provider is not enabled yet in Firebase Console.';
    case 'auth/account-exists-with-different-credential':
      return 'An account already exists using a different sign-in method. Sign in with your original method first.';
    case 'auth/provider-already-linked':
      return 'This sign-in method is already linked to your account.';
    case 'auth/credential-already-in-use':
      return 'Those credentials are already linked to a different Firebase user account.';
    case 'auth/requires-recent-login':
      return 'For your security, please re-authenticate before linking a new sign-in method.';
    default:
      return err?.response?.data?.detail || err?.message || 'Authentication failed. Please try again.';
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [backendProfile, setBackendProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [authActionLoading, setAuthActionLoading] = useState(false);
  const [authError, setAuthError] = useState('');

  const clearAuthError = useCallback(() => setAuthError(''), []);

  const syncBackendProfile = useCallback(async (firebaseUser, forceTokenRefresh = false) => {
    if (!firebaseUser) {
      setBackendProfile(null);
      return null;
    }
    try {
      const token = await firebaseUser.getIdToken(forceTokenRefresh);
      const res = await api.get('/api/auth/me', {
        headers: { Authorization: `Bearer ${token}` },
        timeout: 15000,
      });
      setBackendProfile(res.data);
      return res.data;
    } catch (err) {
      console.warn('Backend user profile sync warning:', err?.response?.data?.detail || err.message);
      return null;
    }
  }, []);

  const logout = useCallback(async () => {
    if (!auth) return;
    setAuthActionLoading(true);
    setAuthError('');
    try {
      await signOut(auth);
      setUser(null);
      setBackendProfile(null);
    } catch (err) {
      setAuthError(formatFirebaseError(err));
    } finally {
      setAuthActionLoading(false);
    }
  }, []);

  useEffect(() => {
    registerUnauthorizedHandler(() => {
      setAuthError('Your session expired. Please sign in again.');
      if (auth) {
        signOut(auth).catch(() => {});
      }
    });
    return () => registerUnauthorizedHandler(null);
  }, []);

  useEffect(() => {
    if (!isFirebaseConfigured || !auth) {
      setLoading(false);
      return undefined;
    }

    let mounted = true;

    getRedirectResult(auth).catch((err) => {
      if (mounted && err) {
        setAuthError(formatFirebaseError(err));
      }
    });

    const unsubscribe = onAuthStateChanged(auth, async (firebaseUser) => {
      if (!mounted) return;

      if (firebaseUser) {
        setUser(mapFirebaseUser(firebaseUser));
        setLoading(false);
        syncBackendProfile(firebaseUser);
      } else {
        setUser(null);
        setBackendProfile(null);
        setLoading(false);
      }
    });

    return () => {
      mounted = false;
      unsubscribe();
    };
  }, [syncBackendProfile]);

  const loginWithGoogle = useCallback(async () => {
    if (!isFirebaseConfigured || !auth || !googleProvider) {
      setAuthError(
        'Firebase authentication is not configured. Please add your REACT_APP_FIREBASE_* environment variables.'
      );
      return false;
    }

    setAuthError('');
    setAuthActionLoading(true);

    try {
      const result = await signInWithPopup(auth, googleProvider);
      if (result?.user) {
        setUser(mapFirebaseUser(result.user));
        await syncBackendProfile(result.user);
      }
      return true;
    } catch (err) {
      if (err?.code === 'auth/popup-blocked') {
        try {
          await signInWithRedirect(auth, googleProvider);
          return true;
        } catch (redirectErr) {
          setAuthError(formatFirebaseError(redirectErr));
          return false;
        }
      }
      setAuthError(formatFirebaseError(err));
      return false;
    } finally {
      setAuthActionLoading(false);
    }
  }, [syncBackendProfile]);

  const registerWithEmail = useCallback(
    async ({ fullName, email, password }) => {
      if (!isFirebaseConfigured || !auth) {
        setAuthError('Firebase authentication is not configured.');
        return { ok: false };
      }

      setAuthError('');
      setAuthActionLoading(true);
      try {
        const cred = await createUserWithEmailAndPassword(auth, email.trim(), password);
        if (fullName?.trim()) {
          await updateProfile(cred.user, { displayName: fullName.trim() });
        }
        await sendEmailVerification(cred.user);
        await cred.user.reload();
        const refreshedUser = auth.currentUser || cred.user;
        setUser(mapFirebaseUser(refreshedUser));
        await syncBackendProfile(refreshedUser, true);
        return { ok: true, emailVerified: Boolean(refreshedUser.emailVerified) };
      } catch (err) {
        setAuthError(formatFirebaseError(err));
        return { ok: false, error: formatFirebaseError(err) };
      } finally {
        setAuthActionLoading(false);
      }
    },
    [syncBackendProfile]
  );

  const loginWithEmail = useCallback(
    async ({ email, password }) => {
      if (!isFirebaseConfigured || !auth) {
        setAuthError('Firebase authentication is not configured.');
        return { ok: false };
      }

      setAuthError('');
      setAuthActionLoading(true);
      try {
        const cred = await signInWithEmailAndPassword(auth, email.trim(), password);
        setUser(mapFirebaseUser(cred.user));
        await syncBackendProfile(cred.user);
        return { ok: true, emailVerified: Boolean(cred.user.emailVerified) };
      } catch (err) {
        const message = formatFirebaseError(err);
        setAuthError(message);
        return { ok: false, error: message };
      } finally {
        setAuthActionLoading(false);
      }
    },
    [syncBackendProfile]
  );

  const sendPasswordReset = useCallback(async (email) => {
    if (!isFirebaseConfigured || !auth) {
      setAuthError('Firebase authentication is not configured.');
      return { ok: false };
    }

    setAuthError('');
    setAuthActionLoading(true);
    try {
      await sendPasswordResetEmail(auth, email.trim());
      return { ok: true };
    } catch (err) {
      // Never leak whether an account exists for a given email
      if (err?.code === 'auth/user-not-found') {
        return { ok: true };
      }
      const message = formatFirebaseError(err);
      setAuthError(message);
      return { ok: false, error: message };
    } finally {
      setAuthActionLoading(false);
    }
  }, []);

  const resendVerificationEmail = useCallback(async () => {
    if (!auth?.currentUser) return { ok: false, error: 'No signed-in user session.' };
    setAuthError('');
    setAuthActionLoading(true);
    try {
      await sendEmailVerification(auth.currentUser);
      return { ok: true };
    } catch (err) {
      const message = formatFirebaseError(err);
      setAuthError(message);
      return { ok: false, error: message };
    } finally {
      setAuthActionLoading(false);
    }
  }, []);

  const refreshVerificationStatus = useCallback(async () => {
    if (!auth?.currentUser) return false;
    setAuthError('');
    setAuthActionLoading(true);
    try {
      await auth.currentUser.reload();
      await auth.currentUser.getIdToken(true);
      const updated = mapFirebaseUser(auth.currentUser);
      setUser(updated);
      if (updated?.emailVerified) {
        await syncBackendProfile(auth.currentUser, true);
      }
      return Boolean(updated?.emailVerified);
    } catch (err) {
      setAuthError(formatFirebaseError(err));
      return false;
    } finally {
      setAuthActionLoading(false);
    }
  }, [syncBackendProfile]);

  const linkPasswordToAccount = useCallback(
    async (password) => {
      if (!auth?.currentUser || !auth.currentUser.email) {
        return { ok: false, error: 'A signed-in account with an email address is required.' };
      }
      setAuthActionLoading(true);
      try {
        const cred = EmailAuthProvider.credential(auth.currentUser.email, password);
        try {
          await linkWithCredential(auth.currentUser, cred);
        } catch (err) {
          if (err?.code === 'auth/requires-recent-login' && googleProvider) {
            await reauthenticateWithPopup(auth.currentUser, googleProvider);
            await linkWithCredential(auth.currentUser, cred);
          } else {
            throw err;
          }
        }
        await auth.currentUser.reload();
        setUser(mapFirebaseUser(auth.currentUser));
        await syncBackendProfile(auth.currentUser, true);
        return { ok: true };
      } catch (err) {
        return { ok: false, error: formatFirebaseError(err) };
      } finally {
        setAuthActionLoading(false);
      }
    },
    [syncBackendProfile]
  );

  const linkGoogleToAccount = useCallback(async () => {
    if (!auth?.currentUser || !googleProvider) {
      return { ok: false, error: 'Google authentication provider is unavailable.' };
    }
    setAuthActionLoading(true);
    try {
      await linkWithPopup(auth.currentUser, googleProvider);
      await auth.currentUser.reload();
      setUser(mapFirebaseUser(auth.currentUser));
      await syncBackendProfile(auth.currentUser, true);
      return { ok: true };
    } catch (err) {
      return { ok: false, error: formatFirebaseError(err) };
    } finally {
      setAuthActionLoading(false);
    }
  }, [syncBackendProfile]);

  const getIdToken = useCallback(async (forceRefresh = false) => {
    if (!auth?.currentUser) return null;
    return auth.currentUser.getIdToken(forceRefresh);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        backendProfile,
        loading,
        authActionLoading,
        authError,
        clearAuthError,
        loginWithGoogle,
        registerWithEmail,
        loginWithEmail,
        sendPasswordReset,
        resendVerificationEmail,
        refreshVerificationStatus,
        linkPasswordToAccount,
        linkGoogleToAccount,
        logout,
        getIdToken,
        isFirebaseConfigured,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return ctx;
}
