"""
Contains a bunch of essential constants
"""

from typing import Final

DB_ESSENTIAL_SECRET_KEYS: Final[tuple[str, ...]] = (
    "CLIENT_ID",
    "AZURE_APP_SCOPE",
    "TENANT_ID",
    "SCOPE",
    "SERVER_HOSTNAME",
    "HTTP_PATH",
    "WORKSPACE_URL",
    "CLIENT_CREDENTIAL",
)

IMAGE_VOLUME_TABLE_NAME: Final[str] = "data_analyst_images"

__all__ = ["DB_ESSENTIAL_SECRET_KEYS", "IMAGE_VOLUME_TABLE_NAME"]
