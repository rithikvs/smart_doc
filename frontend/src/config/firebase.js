import { initializeApp, getApps, getApp } from 'firebase/app';
import {
  getAuth,
  GoogleAuthProvider,
  setPersistence,
  browserLocalPersistence,
} from 'firebase/auth';

function cleanEnvValue(value) {
  const trimmed = (value || '').trim();
  if (!trimmed || trimmed.startsWith('your-') || trimmed === 'undefined' || trimmed === 'null') {
    return '';
  }
  return trimmed;
}

const firebaseConfig = {
  apiKey: cleanEnvValue(process.env.REACT_APP_FIREBASE_API_KEY),
  authDomain: cleanEnvValue(process.env.REACT_APP_FIREBASE_AUTH_DOMAIN) || 'ai-doc-c5de0.firebaseapp.com',
  projectId: cleanEnvValue(process.env.REACT_APP_FIREBASE_PROJECT_ID) || 'ai-doc-c5de0',
  storageBucket: cleanEnvValue(process.env.REACT_APP_FIREBASE_STORAGE_BUCKET) || 'ai-doc-c5de0.firebasestorage.app',
  messagingSenderId: cleanEnvValue(process.env.REACT_APP_FIREBASE_MESSAGING_SENDER_ID),
  appId: cleanEnvValue(process.env.REACT_APP_FIREBASE_APP_ID),
};

export const isFirebaseConfigured = Boolean(
  firebaseConfig.apiKey &&
    firebaseConfig.authDomain &&
    firebaseConfig.projectId &&
    firebaseConfig.appId
);

let firebaseApp = null;
let auth = null;
let googleProvider = null;

if (isFirebaseConfigured) {
  firebaseApp = getApps().length > 0 ? getApp() : initializeApp(firebaseConfig);
  auth = getAuth(firebaseApp);

  setPersistence(auth, browserLocalPersistence).catch((err) => {
    console.warn('Could not enable local Firebase auth persistence:', err);
  });

  googleProvider = new GoogleAuthProvider();
  googleProvider.setCustomParameters({
    prompt: 'select_account',
  });
}

export { firebaseApp, auth, googleProvider };
