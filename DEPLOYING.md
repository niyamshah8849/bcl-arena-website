# Vercel notes (important)

This project is a FastAPI + PostgreSQL app. Vercel is best for the frontend/static hosting, but the Python API + WebSockets + database need a backend host.

## Option 1 (recommended): Frontend on Vercel, backend on Render/Railway/Fly.io
1. Deploy backend (FastAPI + PostgreSQL) on a Python host.
2. Set backend env vars (SECRET_KEY, DATABASE_URL, ADMIN_EMAIL, ADMIN_PASSWORD, CORS_ORIGINS including your Vercel URL).
3. In rontend/js/config.js, set:
   API_BASE: 'https://your-backend-domain'
4. Deploy the rontend folder to Vercel.

## Option 2: Full app on a Python host
Deploy the whole repo to Render/Railway/Fly.io and run uvicorn. This keeps API + UI + WebSockets together (simplest).

## Vercel backend uploads
The API stores image uploads in Vercel Blob when `VERCEL=1`. Create a **public** Blob store and connect it to the backend Vercel project so `BLOB_STORE_ID` and Vercel OIDC credentials are available. The Python SDK dependency is installed from `backend/requirements.txt`. Without a connected store, the upload endpoint returns HTTP 503; local development continues to save files under `frontend/uploads`.

## Local (no network UI issue fixed)
Bootstrap/icons are now bundled locally under rontend/vendor, so the UI works without internet.
