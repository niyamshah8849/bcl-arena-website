# BCL ARENA

**BCL ARENA** is a complete cricket live score and tournament management platform.

- **Public site:** live scores, match centre, tournaments, points table, team/player pages
- **Admin dashboard (owner-only):** manage teams, players, tournaments, fixtures, and score matches ball-by-ball from mobile
- **Scoring engine:** ball-by-ball deliveries are the source of truth; totals/scorecards are calculated from deliveries
- **Live updates:** public match centre updates in real time via WebSockets

## Tech stack
- Frontend: HTML, CSS, JavaScript, Bootstrap 5 (light professional theme)
- Backend: Python FastAPI
- Database: PostgreSQL (works with Docker Compose **or** a local PostgreSQL install)
- Auth: secure admin login (JWT + hashed passwords)
- Real-time: WebSockets

## Project structure
```text
bcl arena website/
  backend/
    app/
      main.py
      config.py
      database.py
      models.py
      schemas.py
      auth.py
      scoring_engine.py
      websocket_manager.py
      seed_admin.py
      routers/
        auth.py
        teams.py
        players.py
        tournaments.py
        matches.py
        scoring.py
        public.py
    requirements.txt
  frontend/
    index.html
    match.html
    tournament.html
    css/styles.css
    js/api.js
    js/home.js
    js/match.js
    js/tournament.js
    admin/
      login.html
      index.html
      js/admin.js
  docker-compose.yml
  .env.example
  README.md
```

## Quick start (Windows, Python 3.14 / 3.11+) â€” Option A: Docker PostgreSQL (recommended)
1. **Copy env file**
   ```powershell
   Copy-Item .env.example .env
   ```
   Edit `.env` and set a strong `ADMIN_PASSWORD` and `SECRET_KEY`.

2. **Start PostgreSQL**
   ```powershell
   docker compose up -d
   ```

3. **Create venv and install backend deps**
   ```powershell
   cd backend
   py -3.14 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```
   (If you use another Python version, replace `py -3.14` with your installed version, e.g. `py -3.11`.)

4. **Create the first admin user**
   ```powershell
   python -m app.seed_admin
   ```

5. **Run the server**
   ```powershell
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

6. Open:
   - Public site: http://localhost:8000/
   - Admin login: http://localhost:8000/admin/login.html

## Quick start â€” Option B: Local PostgreSQL install (no Docker)
1. Install PostgreSQL and create a database/user (example):
   - DB name: `bcl_arena`
   - User: `bcl`
   - Password: `bclpass`

2. Copy `.env.example` to `.env` and set:
   ```env
   DATABASE_URL=postgresql+psycopg://bcl:bclpass@localhost:5432/bcl_arena
   ```
   (Use your real local credentials.)

3. Follow steps 3-6 from Option A (skip `docker compose up`).

## Default admin
The admin is created by `python -m app.seed_admin` using values from `.env`:
- `ADMIN_EMAIL`
- `ADMIN_PASSWORD`
- `ADMIN_NAME`

Change the password before deploying.

## How scoring works
- Every ball is stored in the `deliveries` table (**source of truth**).
- The scoring engine updates innings totals and batting/bowling scorecards transactionally.
- Manual correction endpoint can rebuild innings/scorecards from deliveries.
- Public match page receives live updates over WebSocket (`/api/public/ws/matches/{match_id}`).

## Key API endpoints
- `POST /api/auth/login` - admin login
- `GET /api/public/live` - live matches
- `GET /api/public/matches/{id}` - full match centre data
- `GET /api/public/tournaments/{id}/points` - points table
- `POST /api/admin/teams` / players / tournaments / matches (admin)
- `POST /api/admin/matches/{id}/deliveries` - record a ball (admin)
- `POST /api/admin/matches/{id}/undo-last` - undo last ball (admin)
- `POST /api/admin/matches/{id}/rebuild` - rebuild score from deliveries (admin)

## Mobile scoring
Open the admin dashboard on your phone (same network): `http://<your-pc-ip>:8000/admin/login.html`.
The scoring panel has large tap targets for runs, extras, wicket, and undo.

## Production notes
- Set a long random `SECRET_KEY`.
- Use HTTPS and a managed PostgreSQL database.
- Restrict CORS origins to your domain.
- Run behind a reverse proxy (nginx/Caddy).
- Back up the database regularly (deliveries are your match record).

## Status
This repository contains a working foundation (Phase 1-5 core): public pages, admin auth, team/tournament/match management, ball-by-ball scoring, live WebSocket updates, and points table calculation. Professional external cricket API integration is planned as a configurable adapter (Phase 6).

## Local no-network UI
Bootstrap and Bootstrap Icons are bundled locally in rontend/vendor, so the UI renders even without internet.

## Vercel hosting note
This app includes a FastAPI backend + PostgreSQL + WebSockets. For Vercel, host the rontend as static and deploy the backend separately (Render/Railway/Fly.io), then set rontend/js/config.js API_BASE to your backend URL. See DEPLOYING.md.

