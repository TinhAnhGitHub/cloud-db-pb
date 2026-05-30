"""
Containing all the commands for deployment.
Supports App, Job, and Model/Serving Endpoint deployment types.
"""

from typing import cast, Literal
from pathlib import Path
import yaml
import os
import shutil

from db_iac.schema import ModelDeployConfig, AppDeployConfig, JobDeployConfig
from db_iac.utility.run_cmd import error, run_command, step
from db_iac.utility.path_file import (
    find_project_root,
    read_yaml,
    write_yaml,
    read_variable_overrides,
    read_package_version,
)
from db_iac.command.info_db_command import get_current_databricks_user
from db_iac.command.storage_db_command import (
    create_databricks_volume,
    copy_files_to_databricks_volume,
    copy_files_locally,
)


def bump_version(bump_type: Literal["patch", "minor", "major"] = "patch") -> str:
    """Bump the package version using uv version --bump command.

    Args:
        bump_type: Type of version bump - "patch", "minor", or "major"

    Returns:
        New version string after bumping
    """
    run_command(f"uv version --bump {bump_type}", stream=False)
    new_version = read_package_version()
    step(f"Version bumped to {new_version}")
    return new_version


def load_model_deployment_config(cli_argparse: dict) -> ModelDeployConfig:
    """Load deployment configuration for model/serving endpoint deployment."""
    pyproject_toml_file = cli_argparse.get("pyproject_toml_file", "pyproject.toml")
    project_config_file = cli_argparse.get("project_config_file", "project_config.yaml")
    target = cli_argparse.get("target", "dev")

    project_root = find_project_root()
    pyproject_path = Path(pyproject_toml_file)
    if not pyproject_path.is_absolute():
        pyproject_path = project_root / pyproject_path

    deployment_config = ModelDeployConfig(
        pyproject_toml_file=str(pyproject_path), project_config_file=project_config_file
    )

    overrides = read_variable_overrides(target)
    deploy_config = overrides.get("deploy_config", {})
    if deploy_config:
        step(
            f"Loaded overrides from .databricks/bundle/{target}/variable-overrides.json"
        )
        for field in ModelDeployConfig.model_fields:
            if field in deploy_config and deploy_config[field] is not None:
                setattr(deployment_config, field, deploy_config[field])

    for key, value in cli_argparse.items():
        if value is not None and key in deployment_config.model_fields:
            setattr(deployment_config, key, value)

    return deployment_config


def compile_model_build_info(
    config: ModelDeployConfig, bump_type: Literal["patch", "minor", "major"] = "patch"
):
    """Compile build information for model deployment.

    Args:
        config: Model deployment configuration
        bump_type: Version bump type - "patch", "minor", or "major"
    """
    project_root = find_project_root()

    if config.profile:
        os.environ["DATABRICKS_CONFIG_PROFILE"] = config.profile
        step(f"Using Databricks profile: {config.profile}")

    dist_dir = project_root / "dist"
    if dist_dir.exists():
        shutil.rmtree(dist_dir)

    req_dir = project_root / "requirements"
    if req_dir.exists():
        shutil.rmtree(req_dir)

    dist_dir.mkdir(parents=True, exist_ok=True)
    req_dir.mkdir(parents=True, exist_ok=True)

    # Bump version in pyproject.toml
    bump_version(bump_type)
    user_name = get_current_databricks_user()

    config.build_wheel_name(user_name=user_name)
    print("Wheel name before setting env var:", config.wheel_name)
    print("Requirements name before setting env var:", config.requirements_name)
    os.environ["BUNDLE_VAR_wheel_name"] = cast(str, config.wheel_name)
    os.environ["BUNDLE_VAR_requirements_name"] = cast(str, config.requirements_name)


def build_model_project(config: ModelDeployConfig) -> None:
    """Build the project wheel for model deployment."""
    project_config_file = config.project_config_file
    root_project = find_project_root()

    dist_dir = root_project / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)

    if project_config_file and Path(project_config_file).exists():
        with open(project_config_file, "r") as f:
            project_config: dict = yaml.safe_load(f)

        if "mlflow_config" not in project_config:
            project_config["mlflow_config"] = {}

        project_config["mlflow_config"]["wheel_name"] = config.wheel_name
        project_config["mlflow_config"]["requirements_name"] = config.requirements_name
        write_yaml(str(project_config_file), project_config)

    build_cmd = f"uv build --out-dir {dist_dir}"
    run_command(build_cmd, stream=False)
    wheel_filename: str = cast(str, config.wheel_name)

    built_wheels = list(dist_dir.glob("*.whl"))
    if built_wheels:
        built_wheel = built_wheels[0]
        target_wheel = dist_dir / wheel_filename
        if built_wheel != target_wheel:
            shutil.move(str(built_wheel), str(target_wheel))
            step(f"Renamed wheel to: {wheel_filename}")


def update_model_artifacts(config: ModelDeployConfig):
    """Update deployment artifacts for model (wheel, requirements, volume)."""
    project_root = find_project_root()
    requirements_file_name = cast(str, config.requirements_name)
    wheel_filename = cast(str, config.wheel_name)

    dbfs_wheels_path = config.dbfs_wheels_path
    if dbfs_wheels_path is None:
        error("dbfs_wheels_path is required for model deployment")
        raise ValueError("dbfs_wheels_path is required")

    requirements_local_path = project_root / "requirements" / requirements_file_name
    wheel_local_path = project_root / "dist" / wheel_filename

    exp_cmd = f"uv pip compile pyproject.toml -o {requirements_local_path} --python-platform linux"
    run_command(exp_cmd, stream=False)

    if requirements_local_path.exists():
        os.environ["BUNDLE_VAR_requirements"] = os.path.join(
            "..", str(requirements_local_path)
        )

    create_databricks_volume(dbfs_wheels_path)
    copy_files_to_databricks_volume(str(wheel_local_path), dbfs_wheels_path)
    copy_files_to_databricks_volume(str(requirements_local_path), dbfs_wheels_path)


def deploy_model_and_cleanup(config: ModelDeployConfig):
    """Full model deployment pipeline."""
    try:
        run_command("databricks bundle deploy", timeout=600)
        step("Model deployment completed successfully")
    except Exception as e:
        error(f"Deployment error: {e}")
        raise


def load_app_deployment_config(cli_argparse: dict) -> AppDeployConfig:
    """Load deployment configuration for Databricks App deployment."""
    pyproject_toml_file = cli_argparse.get("pyproject_toml_file", "pyproject.toml")
    target = cli_argparse.get("target", "dev")

    project_root = find_project_root()
    pyproject_path = Path(pyproject_toml_file)
    if not pyproject_path.is_absolute():
        pyproject_path = project_root / pyproject_path

    deployment_config = AppDeployConfig(pyproject_toml_file=str(pyproject_path))

    overrides = read_variable_overrides(target)
    deploy_config = overrides.get("deploy_config", {})
    if deploy_config:
        step(
            f"Loaded overrides from .databricks/bundle/{target}/variable-overrides.json"
        )
        for field in AppDeployConfig.model_fields:
            if field in deploy_config and deploy_config[field] is not None:
                setattr(deployment_config, field, deploy_config[field])

    for key, value in cli_argparse.items():
        if value is not None and key in deployment_config.model_fields:
            setattr(deployment_config, key, value)

    return deployment_config


def compile_app_build_info(
    config: AppDeployConfig, bump_type: Literal["patch", "minor", "major"] = "patch"
):
    """Compile build information for app deployment.

    Args:
        config: App deployment configuration
        bump_type: Version bump type - "patch", "minor", or "major"
    """
    if config.profile:
        os.environ["DATABRICKS_CONFIG_PROFILE"] = config.profile
        step(f"Using Databricks profile: {config.profile}")

    project_root = find_project_root()

    dist_dir = project_root / "dist"
    if dist_dir.exists():
        shutil.rmtree(dist_dir)

    req_dir = project_root / "requirements"
    if req_dir.exists():
        shutil.rmtree(req_dir)

    dist_dir.mkdir(parents=True, exist_ok=True)
    req_dir.mkdir(parents=True, exist_ok=True)

    bump_version(bump_type)
    user_name = get_current_databricks_user()

    config.build_wheel_name(user_name=user_name)

    os.environ["BUNDLE_VAR_wheel_name"] = cast(str, config.wheel_name)
    os.environ["BUNDLE_VAR_requirements_name"] = cast(str, config.requirements_name)


def build_app_project(config: AppDeployConfig) -> None:
    """Build the React frontend and Python wheel for app deployment."""
    root_project = find_project_root()
    dist_dir = root_project / "dist"
    app_dir = root_project / config.app_path

    package_json = app_dir / "package.json"
    if package_json.exists():
        step("Building React frontend...")
        npm_cmd = f"cd {app_dir} && npm ci && npm run build"
        run_command(npm_cmd, timeout=300, stream=True)
        step("React frontend built successfully")

    build_cmd = f"uv build --wheel --out-dir {dist_dir}"
    run_command(build_cmd, timeout=120, stream=False)

    wheel_filename: str = cast(str, config.wheel_name)

    built_wheels = list(dist_dir.glob("*.whl"))
    if built_wheels:
        built_wheel = built_wheels[0]
        target_wheel = dist_dir / wheel_filename
        if built_wheel != target_wheel:
            shutil.move(str(built_wheel), str(target_wheel))
            step(f"Renamed wheel to: {wheel_filename}")


def update_app_config_file(config: AppDeployConfig):
    """Update app.yaml with wheel and python version."""
    project_root = find_project_root()
    app_yaml_path = project_root / config.app_path / "app.yaml"

    if app_yaml_path.exists():
        app_config = read_yaml(str(app_yaml_path))

        if "env" not in app_config:
            app_config["env"] = []

        wheel_found = False
        python_found = False

        for env_var in app_config.get("env", []):
            if env_var.get("name") == "WHEEL_FILE":
                env_var["value"] = config.wheel_name
                wheel_found = True
            elif env_var.get("name") == "PYTHON_VERSION":
                env_var["value"] = config.python_version
                python_found = True

        if not wheel_found:
            app_config["env"].append({"name": "WHEEL_FILE", "value": config.wheel_name})
        if not python_found:
            app_config["env"].append(
                {"name": "PYTHON_VERSION", "value": config.python_version}
            )

        write_yaml(str(app_yaml_path), app_config)
        step(f"Updated {app_yaml_path} with WHEEL_FILE and PYTHON_VERSION")


def update_app_artifacts(config: AppDeployConfig):
    """Update deployment artifacts for app (copy wheel to app directory and upload to volume)."""
    project_root = find_project_root()
    wheel_filename = cast(str, config.wheel_name)
    app_dir = project_root / config.app_path

    # Delete old wheels in app directory
    for old_wheel in app_dir.glob("*.whl"):
        old_wheel.unlink()
        step(f"Deleted old wheel: {old_wheel}")

    wheel_source = project_root / "dist" / wheel_filename
    wheel_dest = app_dir / wheel_filename

    if wheel_source.exists():
        # Copy locally for bundle deployment
        copy_files_locally(str(wheel_source), str(wheel_dest))
        step(f"Copied wheel to app directory: {wheel_dest}")

        # Upload to volume for job access (same path as job deployment uses)
        dbfs_wheels_path = config.dbfs_wheels_path
        if dbfs_wheels_path:
            create_databricks_volume(dbfs_wheels_path)
            copy_files_to_databricks_volume(str(wheel_source), dbfs_wheels_path)
            step(f"Uploaded wheel to volume: {dbfs_wheels_path}/{wheel_filename}")


def deploy_app_and_cleanup(config: AppDeployConfig):
    """Deploy the app and cleanup wheel files."""
    project_root = find_project_root()

    try:
        run_command("databricks bundle deploy", timeout=600)
    except Exception as e:
        error(f"App deployment failed: {e}")
        raise

    wheel_filename = cast(str, config.wheel_name)
    wheel_path = project_root / config.app_path / wheel_filename

    if wheel_path.exists():
        wheel_path.unlink()
        step(f"Cleaned up wheel file: {wheel_path}")


def load_job_deployment_config(cli_argparse: dict) -> JobDeployConfig:
    """Load deployment configuration for Databricks Job deployment."""
    pyproject_toml_file = cli_argparse.get("pyproject_toml_file", "pyproject.toml")
    target = cli_argparse.get("target", "dev")

    project_root = find_project_root()
    pyproject_path = Path(pyproject_toml_file)
    if not pyproject_path.is_absolute():
        pyproject_path = project_root / pyproject_path

    deployment_config = JobDeployConfig(pyproject_toml_file=str(pyproject_path))

    overrides = read_variable_overrides(target)
    deploy_config = overrides.get("deploy_config", {})
    if deploy_config:
        step(
            f"Loaded overrides from .databricks/bundle/{target}/variable-overrides.json"
        )
        for field in JobDeployConfig.model_fields:
            if field in deploy_config and deploy_config[field] is not None:
                setattr(deployment_config, field, deploy_config[field])

    for key, value in cli_argparse.items():
        if value is not None and key in deployment_config.model_fields:
            setattr(deployment_config, key, value)

    return deployment_config


def compile_job_build_info(
    config: JobDeployConfig, bump_type: Literal["patch", "minor", "major"] = "patch"
):
    """Compile build information for job deployment.

    Args:
        config: Job deployment configuration
        bump_type: Version bump type - "patch", "minor", or "major"
    """
    if config.profile:
        os.environ["DATABRICKS_CONFIG_PROFILE"] = config.profile
        step(f"Using Databricks profile: {config.profile}")

    project_root = find_project_root()

    dist_dir = project_root / "dist"
    if dist_dir.exists():
        shutil.rmtree(dist_dir)

    req_dir = project_root / "requirements"
    if req_dir.exists():
        shutil.rmtree(req_dir)

    dist_dir.mkdir(parents=True, exist_ok=True)
    req_dir.mkdir(parents=True, exist_ok=True)

    bump_version(bump_type)
    user_name = get_current_databricks_user()

    config.build_wheel_name(user_name=user_name)

    os.environ["BUNDLE_VAR_wheel_name"] = cast(str, config.wheel_name)
    os.environ["BUNDLE_VAR_requirements_name"] = cast(str, config.requirements_name)
    python_version_file = project_root / ".python-version"
    if python_version_file.exists():
        os.environ["BUNDLE_VAR_python_version"] = (
            python_version_file.read_text().strip()
        )


def build_job_project(config: JobDeployConfig) -> None:
    """Build the project wheel for job deployment."""
    root_project = find_project_root()
    dist_dir = root_project / "dist"

    build_cmd = f"uv build --out-dir {dist_dir}"
    run_command(build_cmd, stream=False)
    wheel_filename: str = cast(str, config.wheel_name)

    built_wheels = list(dist_dir.glob("*.whl"))
    if built_wheels:
        built_wheel = built_wheels[0]
        target_wheel = dist_dir / wheel_filename
        if built_wheel != target_wheel:
            shutil.move(str(built_wheel), str(target_wheel))
            step(f"Renamed wheel to: {wheel_filename}")


def update_job_artifacts(config: JobDeployConfig):
    """Update deployment artifacts for job (requirements, volume)."""
    project_root = find_project_root()
    requirements_file_name = cast(str, config.requirements_name)
    wheel_filename = cast(str, config.wheel_name)

    dbfs_wheels_path = config.dbfs_wheels_path
    print(f"DBFS wheels path: {dbfs_wheels_path}")
    requirements_local_path = project_root / "requirements" / requirements_file_name
    wheel_local_path = project_root / "dist" / wheel_filename

    exp_cmd = f"uv pip compile pyproject.toml -o {requirements_local_path} --python-platform linux"
    run_command(exp_cmd, stream=False)

    if dbfs_wheels_path:
        if requirements_local_path.exists():
            os.environ["BUNDLE_VAR_requirements"] = os.path.join(
                "..", str(requirements_local_path)
            )

        create_databricks_volume(dbfs_wheels_path)
        copy_files_to_databricks_volume(str(wheel_local_path), dbfs_wheels_path)
        copy_files_to_databricks_volume(str(requirements_local_path), dbfs_wheels_path)


def deploy_job(config: JobDeployConfig):
    """Deploy the job to Databricks."""
    try:
        run_command("databricks bundle deploy", timeout=600)
        step(f"Job '{config.job_name}' deployed successfully")
    except Exception as e:
        error(f"Job deployment failed: {e}")
        raise


def run_job(config: JobDeployConfig):
    """Run the deployed job."""
    try:
        run_command(
            f"databricks bundle run {config.job_name} --profile TA", timeout=1800
        )
        step(f"Job '{config.job_name}' completed")
    except Exception as e:
        error(f"Job run failed: {e}")
        raise
