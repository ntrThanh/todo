from app.routers.auth import auth_router, get_current_user, get_current_user_optional
from app.routers.categories import router as categories_router
from app.routers.tasks import router as tasks_router

__all__ = [
    "tasks_router",
    "categories_router",
    "auth_router",
    "get_current_user",
    "get_current_user_optional",
]
