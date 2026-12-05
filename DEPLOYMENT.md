# Aazhi AI — Deployment Guide (Firebase Auth + PostgreSQL + Vercel + Railway)

This guide covers deploying **Aazhi AI** in production with:
- **Firebase Authentication** (Google Sign-In & ID Token verification)
- **Vercel** (React frontend)
- **Railway** (FastAPI + ChromaDB + PyTorch backend + Managed PostgreSQL + Persistent `/data` Volume)

---

## 1. Configure Firebase Project

1. Go to the [Firebase Console](https://console.firebase.google.com/) and create (or open) a project.
2. **Enable Google Sign-In:**
   - Open **Authentication → Sign-in method → Add new provider → Google**.
   - Toggle **Enable**, set your support email, and save.
3. **Register Web App (for Frontend):**
   - Go to **Project Settings → Your apps → Web (`</>`)**.
   - Copy `apiKey`, `authDomain`, `projectId`, `storageBucket`, `messagingSenderId`, `appId`.
4. **Generate Service Account Key (for Backend):**
   - Go to **Project Settings → Service accounts → Generate new private key**.
   - Keep this JSON secret! Never commit it to Git or put it in `frontend/`.
5. **Authorize Production Domains:**
   - Go to **Authentication → Settings → Authorized domains**.
   - Ensure `localhost` (for local dev) and your live Vercel domain (e.g., `your-smartdoc.vercel.app`) are listed.

---

## 2. Deploy Backend & PostgreSQL on Railway

1. **Create / Open Railway Project** linked to your GitHub repo (`backend/` root directory).
2. **Add PostgreSQL Database:**
   - Click **+ New → Database → Add PostgreSQL** in the same Railway project.
3. **Ensure Persistent Volume (`/data`) is attached to the backend service:**
   - Go to **Backend Service → Volumes → Add Volume → Mount Path: `/data`**.
4. **Configure Railway Backend Environment Variables:**
   ```env
   GOOGLE_API_KEY=your-google-gemini-api-key
   GEMINI_MODEL=gemini-3.5-flash-lite
   OPENAI_API_KEY=                              # optional fallback
   DATABASE_URL=${{Postgres.DATABASE_URL}}
   FIREBASE_PROJECT_ID=ai-doc-c5de0
   FIREBASE_SERVICE_ACCOUNT_JSON={"type":"service_account","project_id":"...","private_key_id":"...","private_key":"-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n","client_email":"..."}
   UPLOAD_DIR=/data/uploads
   CHROMA_DIR=/data/chroma_db
   CORS_ORIGINS=https://your-smartdoc.vercel.app,http://localhost:3000
   LOG_LEVEL=INFO
   ```
   > **Tip:** Paste the entire downloaded Firebase service account JSON on one line as `FIREBASE_SERVICE_ACCOUNT_JSON`. Alternatively set `FIREBASE_PROJECT_ID`, `FIREBASE_CLIENT_EMAIL`, and `FIREBASE_PRIVATE_KEY` separately.
5. **Automatic Database Migrations:**
   - `backend/Dockerfile` runs `alembic upgrade head` automatically before starting `uvicorn`, creating the `users`, `documents`, `conversations`, and `messages` tables in PostgreSQL.
6. **Verify Health Endpoint:**
   - Open `https://<your-railway-domain>/api/health` and confirm:
     ```json
     {"status": "healthy", "database": "postgresql", "auth_configured": true}
     ```

---

## 3. Deploy Frontend on Vercel

1. **Import Project** in [Vercel](https://vercel.com/) with **Root Directory** set to `frontend`, **Framework Preset**: `Create React App`, **Build Command**: `npm run build`, **Output Directory**: `build`.
2. **Configure Vercel Environment Variables:**
   ```env
   REACT_APP_API_URL=https://smartdoc-production.up.railway.app
   REACT_APP_FIREBASE_API_KEY=your-firebase-api-key
   REACT_APP_FIREBASE_AUTH_DOMAIN=ai-doc-c5de0.firebaseapp.com
   REACT_APP_FIREBASE_PROJECT_ID=ai-doc-c5de0
   REACT_APP_FIREBASE_STORAGE_BUCKET=ai-doc-c5de0.firebasestorage.app
   REACT_APP_FIREBASE_MESSAGING_SENDER_ID=your-messaging-sender-id
   REACT_APP_FIREBASE_APP_ID=your-firebase-app-id
   ```
   *(All `REACT_APP_*` values are baked in during `npm run build` — trigger a Redeploy in Vercel whenever you update them.)*
3. **Verify CORS & Authorized Domains:**
   - Add your deployed Vercel URL (`https://your-smartdoc.vercel.app`) to:
     1. Railway `CORS_ORIGINS`
     2. Firebase Console → Authentication → Settings → **Authorized domains**

---

## 4. Local Development Setup

### Backend (`backend/.env`)
Copy `backend/.env.example` to `backend/.env`, fill in `GOOGLE_API_KEY`, `DATABASE_URL` (PostgreSQL, or leave blank locally for automatic SQLite dev fallback), and either `FIREBASE_CREDENTIALS_PATH=./firebase-service-account.json` or `FIREBASE_PROJECT_ID`.

```bash
cd backend
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
```

### Frontend (`frontend/.env`)
Copy `frontend/.env.example` to `frontend/.env` and fill in your Firebase Web App credentials plus `REACT_APP_API_URL=http://localhost:8000`.

```bash
cd frontend
npm start
```
