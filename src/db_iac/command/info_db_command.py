"""
Contains the command to retrieve info
"""

import re
import os
import subprocess

from db_iac.utility.run_cmd import error

profile = os.getenv("DATABRICKS_PROFILE", "TA")


def get_current_databricks_user() -> str:
    """Retrieves the username of the currently authenticated Databricks user."""

    result_obj = subprocess.run(
        f"databricks current-user me --profile {profile}",
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
        text=True,
    )
    result = result_obj.stdout
    m = re.search(r'"userName"\s*:\s*"([^@"]+)', result)
    if m:
        return m.group(1)
    return "unknown"


def get_databricks_config():
    """Retrieve Databricks configuration from environment variables."""
    hostname = os.environ.get("DATABRICKS_HOSTNAME")
    token = os.environ.get("DATABRICKS_TOKEN")

    if not hostname or not token:
        error(
            "Environment variables 'DATABRICKS_HOSTNAME' and 'DATABRICKS_TOKEN' must be set."
        )
        raise EnvironmentError("Databricks configuration not set properly.")

    instance = f"https://{hostname}"
    headers = {"Authorization": f"Bearer {token}"}
    return instance, headers
