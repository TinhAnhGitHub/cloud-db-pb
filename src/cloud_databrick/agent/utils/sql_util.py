"""
Databricks SQL connection utilities for the data analyst agent.
Provides Service Principal token acquisition via MSAL and SQL cursor management.
"""

import os
from typing import Any

from databricks import sql
from msal import ConfidentialClientApplication


def get_service_principal_token(add_token_to_env: bool = False) -> str:
    """
    Acquires an Azure AD access token using the Service Principal client credentials flow.
    Reads credentials directly from environment variables.

    Args:
        add_token_to_env (bool): If True, adds the acquired token to the environment variables.

    Returns:
        str: The bearer access token.

    Raises:
        EnvironmentError: If required environment variables are missing.
        Exception: If the token acquisition fails from the Microsoft identity platform.
    """
    client_id = os.environ.get("CLIENT_ID")
    client_credential = os.environ.get("CLIENT_CREDENTIAL")
    tenant_id = os.environ.get("TENANT_ID")
    scope = os.environ.get("SCOPE")
    server_hostname = os.environ.get("SERVER_HOSTNAME")

    missing_vars = [
        k
        for k, v in {
            "CLIENT_ID": client_id,
            "CLIENT_CREDENTIAL": client_credential,
            "TENANT_ID": tenant_id,
            "SCOPE": scope,
            "SERVER_HOSTNAME": server_hostname,
        }.items()
        if not v
    ]
    if missing_vars:
        raise EnvironmentError(
            f"Required environment variables are missing or empty: {', '.join(missing_vars)}. "
            "Ensure CLIENT_ID, CLIENT_CREDENTIAL, TENANT_ID, SCOPE, and SERVER_HOSTNAME are set."
        )

    authority_url = f"https://login.microsoftonline.com/{tenant_id}"
    app = ConfidentialClientApplication(
        client_id=client_id,  # type: ignore
        authority=authority_url,
        client_credential=client_credential,  # type: ignore
    )
    access_token = None
    try:
        result: dict[str, Any] = app.acquire_token_for_client(scopes=[scope])  # type: ignore

        if "access_token" in result:
            access_token = result["access_token"]  # type: ignore
            if add_token_to_env:
                os.environ["DATABRICKS_HOST"] = server_hostname  # type: ignore
                os.environ["DATABRICKS_TOKEN"] = access_token
            return access_token

        error_msg = result.get("error")
        error_desc = result.get("error_description", "No additional details provided.")
        raise Exception(f"MSAL Token Error [{error_msg}]: {error_desc}")

    except Exception as e:
        raise RuntimeError(
            f"Failed to acquire Service Principal token: {str(e)}"
        ) from e


def get_sql_executor():
    """
    Create a Databricks SQL connection using the acquired Service Principal token.

    Returns:
        Connection: A Databricks SQL connection object.

    Raises:
        ValueError: If SERVER_HOSTNAME or HTTP_PATH is not set.
    """
    server_hostname = os.environ.get("SERVER_HOSTNAME")
    http_path = os.environ.get("HTTP_PATH")

    if not server_hostname:
        raise ValueError("SERVER_HOSTNAME environment variable is not set.")
    if not http_path:
        raise ValueError("HTTP_PATH environment variable is not set.")

    access_token = get_service_principal_token()

    connection = sql.connect(
        server_hostname=server_hostname,
        http_path=http_path,
        access_token=access_token,
    )
    return connection


def get_db_cursor():
    """
    Factory function to get a fresh DB connection and cursor.
    Should be called within the worker thread to ensure thread safety.

    Returns:
        tuple: (connection, cursor) - both should be closed after use.
    """
    connection = get_sql_executor()
    cursor = connection.cursor()
    return connection, cursor
