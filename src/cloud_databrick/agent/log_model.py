"""Deploy Data Analyst Agent using MLflow ResponsesAgent."""

import argparse
from pathlib import Path

import mlflow
from mlflow import MlflowClient
from databricks import agents
from loguru import logger
from databricks.sdk import WorkspaceClient


from cloud_databrick.agent.config.models import MlflowModelDeployConfig
from cloud_databrick.agent.utils.permission import (
    configure_service_principal_permissions,
    configure_experiment_permissions,
)


def _parse_sysargs() -> dict:
    """Parse command line arguments (received as named_parameters from job)."""
    parser = argparse.ArgumentParser(description="Deploy Data Analyst Agent")
    parser.add_argument("--target", default="dev", help="Deployment target (dev/prod)")
    parser.add_argument("--endpoint-name", default=None, help="Serving endpoint name")
    parser.add_argument(
        "--wheel-path", required=True, help="Path to wheel file in Volume"
    )
    parser.add_argument(
        "--requirements-path", required=True, help="Path to requirements.txt in Volume"
    )

    args = parser.parse_args()
    return vars(args)


def deploy_agent():
    """Deploy ResponsesAgent to Databricks serving endpoint."""
    input_params = _parse_sysargs()

    deploy_config = MlflowModelDeployConfig.from_local_config()

    catalog = deploy_config.catalog_name
    schema = deploy_config.schema_name
    model_name = deploy_config.model_name
    target = input_params["target"]

    endpoint_name = input_params.get("endpoint_name") or f"{model_name}-{target}"
    wheel_path = input_params["wheel_path"]
    requirements_path = input_params["requirements_path"]

    wheel_name = Path(wheel_path).name

    agent_dir = Path(__file__).parent
    response_agent_path = agent_dir / "executor" / "response_agent.py"

    print(
        f"Deploying agent: model_name='{model_name}', catalog='{catalog}', schema='{schema}', target='{target}'"
    )
    print(f"wheel_path={wheel_path}, requirements_path={requirements_path}")
    print(f"agent_dir={agent_dir}, response_agent_path={response_agent_path}")

    ws = WorkspaceClient()
    ws_me = ws.current_user.me()
    logger.info(f"Deploying as user: {ws_me.user_name} (id: {ws_me.id})")

    experiment_path = deploy_config.experiment_full_path

    # if deploy_config.uc_tracing_enabled and deploy_config.sql_warehouse_id:
    #     logger.info("Unity Catalog tracing enabled with SQL warehouse: {}", deploy_config.sql_warehouse_id)
    #     os.environ["MLFLOW_TRACING_SQL_WAREHOUSE_ID"] = deploy_config.sql_warehouse_id

    #     trace_location = deploy_config.get_trace_location()
    #     logger.info(
    #         f"Trace location: catalog={trace_location.catalog_name}, schema={trace_location.schema_name}, prefix={trace_location.table_prefix}"
    #     )

    #     experiment = mlflow.set_experiment(
    #         experiment_name=experiment_path,
    #         trace_location=trace_location,
    #     )
    #     logger.info(f"Experiment bound to UC trace location: {experiment.trace_location}")
    # else:

    logger.info("Using default MLflow trace storage (no Unity Catalog)")
    if mlflow.get_experiment_by_name(experiment_path) is None:
        mlflow.create_experiment(experiment_path)
    mlflow.set_experiment(experiment_path)

    experiment_id = mlflow.get_experiment_by_name(experiment_path).experiment_id  # type: ignore
    logger.info(f"Experiment: {experiment_path} (ID: {experiment_id})")

    with mlflow.start_run(run_name=f"deploy_{model_name}_{target}"):
        mlflow.log_param("catalog", catalog)
        mlflow.log_param("schema", schema)
        mlflow.log_param("llm_endpoint", deploy_config.llm_endpoint)
        mlflow.log_param("target", target)

        # Following the example pattern:
        # - python_model: full path to model script from installed wheel
        # - code_paths: wheel and requirements (copied to code/ in artifact)
        # - pip_requirements: reference files as code/{filename}
        logged_model = mlflow.pyfunc.log_model(
            name=model_name,
            python_model=str(response_agent_path),
            code_paths=[wheel_path, requirements_path],
            resources=deploy_config.deploy_resources(),
            model_config=deploy_config.to_model_config(),
            input_example=deploy_config.to_input_example(),
            pip_requirements=[
                f"-r {requirements_path}",  # Full Volume path (not code/...)
                f"code/{wheel_name}",  # Relative - MLflow copies from code_paths
            ],
            streamable=deploy_config.streamable,
            metadata={"agent_type": "data_analyst"},
            tags={"resourceType": "Served Model", "target": target},
        )

        logger.info("Model logged: {}", logged_model.model_uri)

    uc_model_fqn = deploy_config.uc_model_fqn
    model_version = mlflow.register_model(
        model_uri=logged_model.model_uri,
        name=uc_model_fqn,
    )
    model_version_number = int(model_version.version)

    logger.info(
        "Model registered: {} (version {})", uc_model_fqn, model_version.version
    )

    client = MlflowClient()
    client.set_model_version_tag(uc_model_fqn, model_version.version, "target", target)

    if deploy_config.alias_model_name:
        client.set_registered_model_alias(
            name=uc_model_fqn,
            alias=deploy_config.alias_model_name,
            version=model_version.version,
        )

        logger.info(f"Alias set: {uc_model_fqn}@{deploy_config.alias_model_name}")

    deployment = agents.deploy(
        model_name=uc_model_fqn,
        model_version=model_version_number,
        endpoint_name=endpoint_name,
        scale_to_zero=True,
        environment_vars={
            **(deploy_config.env_vars or {}),
            "MLFLOW_EXPERIMENT_ID": experiment_id,
            "MLFLOW_TRACING_SQL_WAREHOUSE_ID": deploy_config.sql_warehouse_id or "",
            "ENABLE_MLFLOW_TRACING": "true",
        },
        tags={"resourceType": "Served Model", "target": target},
    )

    logger.info("Deployment successful")
    logger.info("Model: {} (version {})", uc_model_fqn, model_version.version)
    logger.info("Endpoint: {}", deployment.endpoint_name)

    if deploy_config.service_principals or deploy_config.permissions:
        logger.info("Configuring permissions for endpoint: {}", endpoint_name)
        configure_service_principal_permissions(
            endpoint_name=endpoint_name,
            workspace_client=ws,
            service_principal_dict=deploy_config.service_principals,
            permissions=deploy_config.permissions,
        )
    else:
        logger.info("No permissions configured, skipping permission setup")

    if deploy_config.experiment_permissions:
        logger.info(
            "Configuring experiment permissions for experiment ID: {}", experiment_id
        )
        configure_experiment_permissions(
            workspace_client=ws,
            experiment_id=experiment_id,
            experiment_permissions=deploy_config.experiment_permissions,
        )

    return deployment


if __name__ == "__main__":
    deploy_agent()
