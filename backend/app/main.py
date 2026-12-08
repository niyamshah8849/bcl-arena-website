from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from .config import settings
from .database import engine, Base
from .routers import auth, teams, players, tournaments, matches, scoring, public, uploads

# Create tables on startup (simple for this project; migrations can be added later)
Base.metadata.create_all(bind=engine)


def _ensure_sqlite_schema_compat():
    """Lightweight SQLite compatibility patch for existing local DBs (no migrations)."""
    if not settings.database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        # deliveries columns
        dcols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(deliveries)").fetchall()]
        if dcols and "is_free_hit" not in dcols:
            conn.exec_driver_sql("ALTER TABLE deliveries ADD COLUMN is_free_hit BOOLEAN NOT NULL DEFAULT 0")
        if dcols and "over_mode" not in dcols:
            conn.exec_driver_sql("ALTER TABLE deliveries ADD COLUMN over_mode VARCHAR(20) NOT NULL DEFAULT 'normal'")
        if dcols and "over_target" not in dcols:
            conn.exec_driver_sql("ALTER TABLE deliveries ADD COLUMN over_target INTEGER")

        # matches columns
        mcols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(matches)").fetchall()]
        if mcols and "current_over_mode" not in mcols:
            conn.exec_driver_sql("ALTER TABLE matches ADD COLUMN current_over_mode VARCHAR(20) NOT NULL DEFAULT 'normal'")
        if mcols and "current_over_target" not in mcols:
            conn.exec_driver_sql("ALTER TABLE matches ADD COLUMN current_over_target INTEGER")


_ensure_sqlite_schema_compat()

app = FastAPI(title=settings.app_name, version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(teams.router)
app.include_router(players.router)
app.include_router(tournaments.router)
app.include_router(matches.router)
app.include_router(scoring.router)
app.include_router(public.router)
app.include_router(uploads.router)


@app.get("/api/health")
def health():
    return {"ok": True, "app": settings.app_name}


# Serve frontend
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
    app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")
    app.mount("/admin/js", StaticFiles(directory=str(FRONTEND_DIR / "admin" / "js")), name="admin-js")
    app.mount("/vendor", StaticFiles(directory=str(FRONTEND_DIR / "vendor")), name="vendor")
    uploads_dir = FRONTEND_DIR / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")

    @app.get("/")
    def index():
        return FileResponse(str(FRONTEND_DIR / "index.html"))

    @app.get("/match.html")
    def match_page():
        return FileResponse(str(FRONTEND_DIR / "match.html"))

    @app.get("/tournament.html")
    def tournament_page():
        return FileResponse(str(FRONTEND_DIR / "tournament.html"))

    @app.get("/admin/login.html")
    def admin_login_page():
        return FileResponse(str(FRONTEND_DIR / "admin" / "login.html"))

    @app.get("/admin/")
    def admin_page():
        return FileResponse(str(FRONTEND_DIR / "admin" / "index.html"))

    @app.get("/admin/index.html")
    def admin_index_page():
        return FileResponse(str(FRONTEND_DIR / "admin" / "index.html"))

