# SmartDoc AI — Deployment Guide (Vercel + Railway + Docker)

This guide covers deploying **SmartDoc AI** in production with the React frontend on **Vercel** and the FastAPI + ChromaDB + PyTorch backend on **Railway**.

---

## 1. Deploy Backend on Railway

1. **Create a New Project** in [Railway](https://railway.app/) and select **Deploy from GitHub repo** (`rithikvs/smart_doc`).
2. **Set Root Directory** to `backend` (Railway will automatically detect `backend/Dockerfile` and `backend/railway.toml`).
3. **Add a Persistent Volume** (critical so uploaded PDFs and ChromaDB embeddings survive redeploys):
   - Go to your Railway backend service → **Volumes** → **Add Volume**.
   - Set **Mount Path** to `/data`.
4. **Configure Environment Variables** in Railway → **Variables**:
   ```env
   GOOGLE_API_KEY=your-google-gemini-api-key
   GEMINI_MODEL=gemini-3.5-flash-lite
   OPENAI_API_KEY=                        # optional
   UPLOAD_DIR=/data/uploads
   CHROMA_DIR=/data/chroma_db
   CORS_ORIGINS=https://your-frontend.vercel.app
   LOG_LEVEL=INFO
   ```
   > **Resource Note:** The backend loads PyTorch + `sentence-transformers` (`all-MiniLM-L6-v2`) + ChromaDB, requiring roughly **1–1.5 GB RAM**. Ensure your Railway plan/service has at least 2 GB memory available.
5. **Generate Domain**: Go to **Settings → Networking → Generate Domain** (e.g., `https://smartdoc-backend-production.up.railway.app`).
6. **Verify Health**: Open `https://<your-railway-domain>/api/health` and confirm `{"status": "healthy"}`.

---

## 2. Deploy Frontend on Vercel

1. **Import Project** in [Vercel](https://vercel.com/) from your GitHub repository (`rithikvs/smart_doc`).
2. **Configure Project Settings**:
   - **Framework Preset:** Create React App
   - **Root Directory:** `frontend`
   - **Build Command:** `npm run build`
   - **Output Directory:** `build`
3. **Set Environment Variables**:
   ```env
   REACT_APP_API_URL=https://<your-railway-domain>
   ```
   *(Do not include a trailing slash.)*
4. **Deploy**: Click **Deploy**. `frontend/vercel.json` handles SPA rewrites automatically.
5. **Update Railway CORS**: Copy your live Vercel URL (`https://your-app.vercel.app`) and make sure it is set in Railway's `CORS_ORIGINS` variable (comma-separated if multiple domains).

---

## 3. Alternative: Full-Stack Docker Compose (VPS / Local)

```bash
# Set required environment variables in shell or root .env
export GOOGLE_API_KEY=your-google-gemini-api-key

docker compose up -d --build
```

- Frontend (Nginx): `http://localhost` (proxies `/api/*` to `backend:8000`)
- Backend API: `http://localhost:8000`
- Persistent data mounted at `./backend/uploads` and `./backend/chroma_db`.
