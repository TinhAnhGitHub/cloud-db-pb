"""Backend API route registrations."""

from .auth_api import router as auth_router
from .chat_api import router as chat_router
from .data_api import router as data_router
from .files_api import router as files_router
from .settings_api import router as settings_router

ROUTERS = [auth_router, files_router, chat_router, data_router, settings_router]
