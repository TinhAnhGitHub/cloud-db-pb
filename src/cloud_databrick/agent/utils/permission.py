from typing import cast, Any
from loguru import logger
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import (
    ServingEndpointAccessControlRequest,
    ServingEndpointDetailed,
    ServingEndpointPermissionLevel,
)
from databricks.sdk.service.ml import (
    ExperimentAccessControlRequest,
    ExperimentPermissionLevel,
)


def get_endpoint(
    endpoint_name: str, workspace_client: WorkspaceClient
) -> ServingEndpointDetailed | None:
    """
    Get a serving endpoint by name.

    Args:
        endpoint_name: Name of the serving endpoint

    Returns:
        Endpoint object if found, None otherwise
    """
    try:
        endpoint = workspace_client.serving_endpoints.get(name=endpoint_name)
        logger.info(f"Endpoint '{endpoint_name}' exists (state: {endpoint.state})")
        return endpoint
    except Exception as e:
        logger.warning(f"Endpoint '{endpoint_name}' does not exist: {e}")
        return None


def configure_experiment_permissions(
    experiment_id: str,
    experiment_permissions: dict[str, Any],
    workspace_client: WorkspaceClient | None = None,
):
    if workspace_client is None:
        workspace_client = WorkspaceClient()

    for sp_key, sp_config in experiment_permissions.items():
        service_principal_name = sp_config.get("service_principal_name")
        permission_level_str = sp_config.get("permission_level", "CAN_QUERY")
        if not service_principal_name:
            logger.warning(
                f"Service principal name is missing for '{sp_key}'. Skipping experiment permission configuration."
            )
            continue

        perm_level = ExperimentPermissionLevel[permission_level_str]
        access_control_request = ExperimentAccessControlRequest(
            service_principal_name=service_principal_name,
            permission_level=perm_level,
        )

        try:
            workspace_client.experiments.set_permissions(
                experiment_id=experiment_id,
                access_control_list=[access_control_request],
            )
            logger.info(
                f"Set experiment permission for service principal '{service_principal_name}' to '{permission_level_str}' on experiment '{experiment_id}'"
            )
        except Exception as e:
            logger.error(
                f"Failed to set experiment permissions for service principal '{service_principal_name}': {e}"
            )


def configure_service_principal_permissions(
    endpoint_name: str,
    workspace_client: WorkspaceClient | None = None,
    service_principal_dict: dict[str, dict[str, str]] | None = None,
    permissions: dict[str, Any] | None = None,
):
    """Configure permissions for service principle, users, and groups for an endpoint
    Args:
        endpoint_name (str): The name of the endpoint to configure permissions for
        service_principals: Dict of service principal configurations
            Example:
            {
                "streaming_app": {
                    "service_principal_name": "xxx-xxx-xxx",
                    "permission_level": "CAN_QUERY"
                }
            }
    """
    if not service_principal_dict and not permissions:
        print("No permissions configured. Skipping permission setup.")
        return

    workspace_client = workspace_client or WorkspaceClient()
    endpoint = get_endpoint(endpoint_name, workspace_client)

    if not endpoint:
        logger.error(
            f"Cannot configure permissions: Endpoint '{endpoint_name}' not found."
        )
        return
    endpoint = cast(ServingEndpointDetailed, endpoint)

    access_control_list = []
    if service_principal_dict:
        for sp_key, sp_config in service_principal_dict.items():
            service_principal_name = sp_config.get("service_principal_name")
            permission_level_str = sp_config.get("permission_level", "CAN_QUERY")
            if not service_principal_name:
                logger.warning(
                    f"Service principal name is missing for '{sp_key}'. Skipping permission configuration."
                )
                continue

            perm_level = ServingEndpointPermissionLevel[permission_level_str]
            access_control_request = ServingEndpointAccessControlRequest(
                service_principal_name=service_principal_name,
                permission_level=perm_level,
            )
            access_control_list.append(access_control_request)

            logger.info(
                f"Setting permission for service principal '{service_principal_name}' to '{permission_level_str}' on endpoint '{endpoint_name}'"
            )

    if permissions and "users" in permissions:
        for user_config in permissions["users"]:
            email = user_config.get("email")
            perm_level_str = user_config.get("permission_level", "CAN_QUERY")

            if email:
                perm_level = ServingEndpointPermissionLevel[perm_level_str]
                access_control_list.append(
                    ServingEndpointAccessControlRequest(
                        user_name=email, permission_level=perm_level
                    )
                )
                logger.info(f"-> Adding user: {email} with {perm_level_str}")

    if permissions and "groups" in permissions:
        for group_config in permissions["groups"]:
            group_name = group_config.get("name")
            perm_level_str = group_config.get("permission_level", "CAN_QUERY")

            if group_name:
                perm_level = ServingEndpointPermissionLevel[perm_level_str]
                access_control_list.append(
                    ServingEndpointAccessControlRequest(
                        group_name=group_name, permission_level=perm_level
                    )
                )
                logger.info(f"-> Adding group: {group_name} with {perm_level_str}")

    if not access_control_list:
        logger.info(
            f"No valid service principal permissions to set for endpoint '{endpoint_name}'. Skipping permission update."
        )
        return

    try:
        workspace_client.serving_endpoints.set_permissions(
            serving_endpoint_id=endpoint.id,  # type:ignore
            access_control_list=access_control_list,
        )
        logger.info(f"Permissions updated successfully for endpoint '{endpoint_name}'")
    except Exception as e:
        logger.error(
            f"Failed to update permissions for endpoint '{endpoint_name}': {e}"
        )
