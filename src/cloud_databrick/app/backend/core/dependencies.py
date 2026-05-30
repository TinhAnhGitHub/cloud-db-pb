"""FastAPI dependency helpers for the backend."""

from functools import lru_cache
import os
from urllib.parse import quote_plus

from loguru import logger
from databricks.sdk import WorkspaceClient
from fastapi import Depends, HTTPException, Request
from msal import ConfidentialClientApplication

from .config import AppConfig, settings
from ..models import CurrentUserResponse
from ..repositories.dbsql_repo import DBSQLRepository
from ..services.chat_service import ChatService
from ..repositories.chathistory_repo import ChatHistoryRepository
from ..services.file_service import FileService


@lru_cache
def get_app_settings() -> AppConfig:
    logger.debug("get_app_settings called (cached)")
    return settings


def _get_service_principal_token_msal() -> str | None:
    """Get Azure AD token via MSAL using secrets from dbutils or env.

    Returns None if credentials not available or token acquisition fails.
    """
    client_id = None
    client_credential = None
    tenant_id = None
    scope = None

    try:
        from databricks.sdk.runtime import dbutils  # type: ignore

        scope_name = os.getenv("SECRET_SCOPE", "cloud-databrick-secrets")
        client_id = dbutils.secrets.get(scope=scope_name, key="CLIENT_ID")
        client_credential = dbutils.secrets.get(
            scope=scope_name, key="CLIENT_CREDENTIAL"
        )
        tenant_id = dbutils.secrets.get(scope=scope_name, key="TENANT_ID")
        scope = dbutils.secrets.get(scope=scope_name, key="SCOPE")
        logger.debug(f"Loaded MSAL credentials from dbutils scope '{scope_name}'")
    except (ImportError, Exception) as e:
        logger.debug(f"dbutils not available: {e}")
        client_id = os.getenv("CLIENT_ID")
        client_credential = os.getenv("CLIENT_CREDENTIAL")
        tenant_id = os.getenv("TENANT_ID")
        scope = os.getenv("SCOPE")

    if not all([client_id, client_credential, tenant_id, scope]):
        logger.debug("MSAL credentials incomplete, skipping")
        return None

    try:
        from typing import cast

        authority_url = f"https://login.microsoftonline.com/{tenant_id}"
        app = ConfidentialClientApplication(
            client_id=client_id,
            authority=authority_url,
            client_credential=client_credential,
        )
        result: dict = cast(dict, app.acquire_token_for_client(scopes=[scope]))

        if "access_token" in result:
            logger.info("MSAL token acquired successfully")
            return result["access_token"]

        error_msg = result.get("error", "unknown")
        error_desc = result.get("error_description", "")
        logger.warning(f"MSAL token failed: {error_msg} - {error_desc}")
        return None

    except Exception as e:
        logger.warning(f"MSAL exception: {e}")
        return None


def get_workspace_client(request: Request) -> WorkspaceClient:
    """Build a Databricks SDK client for the current request.

    Auth priority:
    1. OBO token from forwarded header (user identity)
    2. PAT token from settings/env (legacy)
    3. MSAL Azure AD token via service principal
    4. SDK default config (fallback)
    """
    logger.debug("=== get_workspace_client: Building WorkspaceClient ===")

    forwarded_token = (
        request.headers.get("x-forwarded-access-token")
        or request.headers.get("X-Forwarded-Access-Token")
        or request.headers.get("x-databricks-access-token")
    )
    host = settings.databricks_host or os.getenv("DATABRICKS_HOST")

    # 1. OBO token (user identity)
    if forwarded_token:
        logger.info("Token source: x-forwarded-access-token (OBO user)")
        if host:
            return WorkspaceClient(host=host, token=forwarded_token, auth_type="pat")
        return WorkspaceClient(token=forwarded_token, auth_type="pat")

    # 2. PAT token (legacy)
    fallback_token = settings.databricks_token or os.getenv("DATABRICKS_TOKEN")
    if fallback_token:
        logger.info("Token source: PAT from settings/env")
        if host:
            return WorkspaceClient(host=host, token=fallback_token, auth_type="pat")
        return WorkspaceClient(token=fallback_token, auth_type="pat")

    msal_token = _get_service_principal_token_msal()
    if msal_token:
        logger.info("Token source: MSAL Azure AD (service principal)")
        if host:
            return WorkspaceClient(host=host, token=msal_token, auth_type="pat")
        return WorkspaceClient(token=msal_token, auth_type="pat")

    logger.info("Token source: SDK default config")
    return WorkspaceClient()


def get_current_user(
    request: Request,
    workspace_client: WorkspaceClient = Depends(get_workspace_client),
) -> CurrentUserResponse:
    logger.debug("=== get_current_user: Resolving Databricks user ===")

    forwarded_token = request.headers.get(
        "x-forwarded-access-token"
    ) or request.headers.get("X-Forwarded-Access-Token")

    if forwarded_token:
        try:
            me = workspace_client.current_user.me()
            logger.debug(f"SDK returned user: id={getattr(me, 'id', 'unknown')}")
            email = (
                me.emails[0].value
                if hasattr(me, "emails") and me.emails
                else me.user_name
            )
            display_name = me.display_name or email.split("@")[0]
            avatar_url = f"https://ui-avatars.com/api/?name={quote_plus(display_name)}"
            user_id = str(me.id)
            logger.info(
                f"Resolved user via OBO token: id={user_id}, email={email}, display_name={display_name}"
            )
            return CurrentUserResponse(
                user_id=user_id,
                email=email,
                display_name=display_name,
                avatar_url=avatar_url,
            )
        except Exception as exc:
            logger.error(f"Failed to resolve Databricks user via OBO: {exc}")
            raise HTTPException(
                status_code=401, detail="Unable to resolve Databricks user"
            ) from exc

    forwarded_user = request.headers.get("x-forwarded-user", "")
    forwarded_email = request.headers.get("x-forwarded-email", "")
    forwarded_username = request.headers.get("x-forwarded-preferred-username", "")

    if forwarded_user or forwarded_email:
        user_id = forwarded_user.split("@")[0] if forwarded_user else ""
        email = forwarded_email or forwarded_username or user_id
        display_name = email.split("@")[0] if "@" in email else email
        avatar_url = f"https://ui-avatars.com/api/?name={quote_plus(display_name)}"
        logger.info(
            f"Resolved user from forwarded headers: id={user_id}, email={email}, display_name={display_name}"
        )
        return CurrentUserResponse(
            user_id=user_id,
            email=email,
            display_name=display_name,
            avatar_url=avatar_url,
        )

    try:
        me = workspace_client.current_user.me()
        email = (
            me.emails[0].value if hasattr(me, "emails") and me.emails else me.user_name
        )
        display_name = me.display_name or email.split("@")[0]
        avatar_url = f"https://ui-avatars.com/api/?name={quote_plus(display_name)}"
        user_id = str(me.id)
        logger.info(
            f"Resolved user via service principal SDK: id={user_id}, email={email}"
        )
        return CurrentUserResponse(
            user_id=user_id,
            email=email,
            display_name=display_name,
            avatar_url=avatar_url,
        )
    except Exception as exc:
        logger.error(f"Failed to resolve Databricks user: {exc}")
        raise HTTPException(
            status_code=401, detail="Unable to resolve Databricks user"
        ) from exc


def get_dbsql_repo(
    wc: WorkspaceClient = Depends(get_workspace_client),
) -> DBSQLRepository:
    logger.debug("Creating DBSQLRepository for request")
    repo = DBSQLRepository(
        workspace_client=wc,
        warehouse_id=settings.warehouse_id,
        catalog=settings.uc_catalog,
        schema=settings.uc_schema,
    )
    logger.debug("DBSQLRepository created")
    return repo


def get_file_service(
    wc: WorkspaceClient = Depends(get_workspace_client),
    repo: DBSQLRepository = Depends(get_dbsql_repo),
) -> FileService:
    logger.debug("Creating FileService for request")
    service = FileService(workspace_client=wc, dbsql_repo=repo)
    logger.debug("FileService created")
    return service


def get_chat_history_repo(
    repo: DBSQLRepository = Depends(get_dbsql_repo),
) -> ChatHistoryRepository:
    logger.debug("Creating ChatHistoryRepository for request")
    return ChatHistoryRepository(dbsql_repo=repo)


def get_chat_service(
    wc: WorkspaceClient = Depends(get_workspace_client),
    history_repo: ChatHistoryRepository = Depends(get_chat_history_repo),
) -> ChatService:
    logger.debug("Creating ChatService with history repo and workspace client")
    service = ChatService(history_repo=history_repo, workspace_client=wc)
    logger.debug("ChatService created")
    return service
