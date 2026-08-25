from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import SessionLocal, get_db, init_db
from app.models.user import User
from app.routers import auth_router, categories_router, get_current_user, tasks_router
from app.services.dashboard_service import DashboardService
from app.services.task_engine import TaskEngine

# Base directory for resolving static and template paths
BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: initialize SQLite database and sync tasks for today
    init_db()
    db = SessionLocal()
    try:
        engine = TaskEngine(db)
        engine.run_daily_sync()
    finally:
        db.close()
    yield
    # Shutdown logic (if any)


app = FastAPI(
    title=settings.APP_NAME,
    description="Personal Daily Todo Web App powered by FastAPI, Jinja2, HTMX, Alpine.js and Tailwind CSS",
    version="0.1.0",
    debug=settings.DEBUG,
    lifespan=lifespan,
)

# Mount static files
static_dir = BASE_DIR / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Include routers
app.include_router(auth_router)
app.include_router(tasks_router)
app.include_router(categories_router)

# Configure Jinja2 templates
templates_dir = BASE_DIR / "templates"
templates = Jinja2Templates(directory=str(templates_dir))


@app.get("/health", response_class=JSONResponse, tags=["Health"])
async def health_check():
    """
    Health check endpoint to verify service status.
    """
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
        "debug": settings.DEBUG,
    }


@app.get("/", response_class=HTMLResponse, tags=["Pages"])
async def get_dashboard(
    request: Request,
    target_date: str | None = None,
    category_id: int | None = None,
    filter: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Render main dashboard page using Jinja2 templates.
    Runs Task Engine first, then loads and aggregates dashboard data for the active date.
    """
    parsed_date = None
    if target_date:
        try:
            parsed_date = date.fromisoformat(target_date)
        except ValueError:
            parsed_date = None

    dashboard_service = DashboardService(db, user_id=current_user.id)
    dashboard_data = dashboard_service.get_dashboard_data(
        target_date=parsed_date,
        category_id=category_id,
        filter_type=filter,
    )

    context = {
        "request": request,
        "app_name": settings.APP_NAME,
        "current_user": current_user,
        **dashboard_data,
    }

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context=context,
    )
