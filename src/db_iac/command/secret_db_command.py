"""Setup databricks secret management commands."""

from dotenv import dotenv_values
from db_iac.utility.run_cmd import error, warning, run_command, step, info


def setup_secrets(scope_name: str = "cloud-databrick-secrets", profile: str = "TA"):
    """load secrets from .env and set up in Databricks secret scope"""

    env_vars = dotenv_values()  # reads .env into a dict

    if not env_vars:
        warning("No environment variables found in .env file.")
        return

    create_scope_cmd = (
        f"databricks secrets create-scope {scope_name} --profile {profile}"
    )
    try:
        run_command(create_scope_cmd)
        info(f"Created secret scope: {scope_name}")
    except Exception:
        step(f"Secret scope '{scope_name}' already exists, skipping creation.")

    # Put secrets into the scope
    command = f"""databricks secrets put-secret {{scope_name}} {{key}} --string-value "{{value}}" --profile {profile} """

    for key, value in env_vars.items():
        if value is None:
            warning(f"{key} has no value in .env file.")
            continue
        try:
            run_command(command.format(scope_name=scope_name, key=key, value=value))
            info(f"Secret {key} set successfully in scope {scope_name}.")
        except Exception as e:
            error(f"Failed to set secret {key}: {e}")
