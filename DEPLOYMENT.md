# Aazhi AI — Production Deployment Guide (Firebase + Appwrite + Render + Vercel)

This guide covers deploying **Aazhi AI** in production with:
- **Firebase Authentication** (Email/Password, Google Sign-In, ID token verification)
- **Cloud Firestore** (Metadata, conversations, messages, usage stats, and native 768-dim Vector Search)
- **Appwrite Cloud Storage** (Private bucket `6b16977a000846f28a3a` on `https://sgp.cloud.appwrite.io/v1`)
- **Google Gemini AI & Embeddings** (`gemini-flash-lite-latest` + fallback models + `gemini-embedding-001` at 768 dimensions)
- **Render** (Docker-based CPU-only FastAPI backend, 512 MB RAM friendly)
- **Vercel** (React SPA frontend)

---

## 1. Configure Firebase (`ai-doc-c5de0`)

1. Open [Firebase Console](https://console.firebase.google.com/project/ai-doc-c5de0).
2. **Authentication:** Enable **Email/Password** and **Google** providers. Add authorized domains:
   - `localhost`
   - `smart-doc-hl9y.vercel.app`
   - `smart-doc-sigma-lake.vercel.app`
3. **Cloud Firestore (Native mode):** Deploy rules and vector indexes:
   ```powershell
   npx firebase-tools deploy --only firestore --project ai-doc-c5de0
   ```
   *(Do not deploy Firebase Storage; private files are stored in Appwrite Storage.)*
4. **Service Account JSON (for Render):**
   Download from **Project Settings -> Service accounts -> Generate new private key**, keep secret locally, and pass its single-line JSON as `FIREBASE_SERVICE_ACCOUNT_JSON` on Render.

---

## 2. Configure Appwrite Private Storage (`6b16977a000846f28a3a`)

1. Endpoint: `https://sgp.cloud.appwrite.io/v1`, Project ID: `6b16977a000846f28a3a`.
2. Verify your private bucket (`APPWRITE_BUCKET_ID`) has **enabled = true**, **file limit >= 20 MB**, and **empty permissions `[]`** (zero public read/write/delete access).
3. Restrict the server API key (`APPWRITE_API_KEY`) to scopes: `files.read`, `files.write`, `buckets.read`.

---

## 3. Deploy FastAPI Backend on Render (Docker Runtime)

`render.yaml` deploys `backend/Dockerfile` (`runtime: docker`, `rootDir: backend`, `healthCheckPath: /api/health`):

Set these **Render Environment Variables**:
```env
ENVIRONMENT=production
LOG_LEVEL=INFO
FIREBASE_PROJECT_ID=ai-doc-c5de0
FIREBASE_SERVICE_ACCOUNT_JSON=<single-line Firebase service account JSON>
STORAGE_PROVIDER=appwrite
APPWRITE_ENDPOINT=https://sgp.cloud.appwrite.io/v1
APPWRITE_PROJECT_ID=6b16977a000846f28a3a
APPWRITE_BUCKET_ID=<your Appwrite bucket ID>
APPWRITE_API_KEY=<your Appwrite server API key>
GOOGLE_API_KEY=<your Gemini API key>
GEMINI_MODEL=gemini-flash-lite-latest
GEMINI_FALLBACK_MODELS=gemini-3.1-flash-lite-preview,gemini-3-flash-preview
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
EMBEDDING_DIMENSION=768
MAX_UPLOAD_SIZE_MB=20
MAX_CONCURRENT_PROCESSORS=1
CORS_ORIGINS=https://smart-doc-hl9y.vercel.app,https://smart-doc-sigma-lake.vercel.app,http://localhost:3000,http://localhost:3001
```
Remove obsolete variables (`DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `REQUIRE_POSTGRES`, `FIREBASE_STORAGE_BUCKET`, `AWS_*`, `NEON_*`, `CHROMA_DIR`).

Verify after deploy:
- `https://<your-render-service>.onrender.com/api/health` -> HTTP `200`, `"status": "healthy"`
- `https://<your-render-service>.onrender.com/api/health/ready` -> HTTP `200`, `"status": "ready"`

---

## 4. Deploy React Frontend on Vercel

1. Root Directory: `frontend`, Framework: `Create React App`, Build: `npm run build`, Output: `build`.
2. Environment Variables:
   ```env
   REACT_APP_API_URL=https://<your-render-service>.onrender.com
   REACT_APP_FIREBASE_API_KEY=<Firebase web API key>
   REACT_APP_FIREBASE_AUTH_DOMAIN=ai-doc-c5de0.firebaseapp.com
   REACT_APP_FIREBASE_PROJECT_ID=ai-doc-c5de0
   REACT_APP_FIREBASE_MESSAGING_SENDER_ID=144577092440
   REACT_APP_FIREBASE_APP_ID=1:144577092440:web:78f0a21f4019cef970632d
   ```
3. Redeploy Vercel (**Clear Build Cache**) whenever `REACT_APP_API_URL` changes.
