"""PI-AI-OS backend application."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from backend.api.system import router as system_router

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="PI-AI-OS")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(system_router, prefix="/api")
app.mount("/dashboard-assets", StaticFiles(directory=FRONTEND_DIR), name="dashboard-assets")


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """Send visitors to the system dashboard."""
    return RedirectResponse(url="/dashboard")


@app.get("/dashboard", include_in_schema=False)
def dashboard() -> FileResponse:
    """Serve the single-page system dashboard."""
    return FileResponse(FRONTEND_DIR / "index.html")
