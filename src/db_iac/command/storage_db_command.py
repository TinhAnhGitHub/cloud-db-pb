"""
db_command.py
This file will contains some of the convenience helpers that wraps the databricks-cli
"""

import glob
import re
import shutil
from pathlib import Path
from db_iac.utility.run_cmd import run_command, run_command_result, info, warning, error


def copy_files_locally(source_file: str, destination_file: str) -> None:
    """Copy a file from source path to destination path on the local filesystem.

    This function copies a file using shutil.copy2 which preserves file metadata.
    If the source file doesn't exist, a warning is printed but no exception is raised.

    Args:
        source_file: Path to the source file to copy
        destination_file: Path where the file should be copied to
    """
    source_path = Path(source_file)
    dest_path = Path(destination_file)

    if source_path.exists():
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_file, destination_file)
        info(f"Copied file from {source_file} to {destination_file}")
    else:
        warning(f"Source file not found: {source_file}")


def create_databricks_volume(volume_path: str):
    """Create a Unity Catalog volume if it doesn't exist.

    Args:
        volume_path: UC volume path like /Volumes/catalog/schema/volume or dbfs:/Volumes/...
    """
    clean_path = volume_path.replace("dbfs:/", "").lstrip("/")
    parts = clean_path.split("/")

    if len(parts) < 4:
        error(f"Invalid volume path format: {volume_path}")
        raise ValueError(f"Expected /Volumes/catalog/schema/volume, got {volume_path}")

    catalog = parts[1]
    schema = parts[2]
    volume_name = parts[3] if len(parts) > 3 else "volume"

    try:
        run_command(
            f"databricks volumes create {catalog} {schema} {volume_name} MANAGED",
            stream=False,
        )
    except Exception as e:
        if "already exists" in str(e).lower():
            info(f"Volume {volume_path} already exists, skipping creation.")
        else:
            error(f"Error creating volume {volume_path}: {e}")
            raise


def copy_files_to_databricks_volume(src_pattern: str, destination: str) -> None:
    """Uses the Databricks CLI to copy files matching a glob pattern
    to a destination on a Databricks volume.
    """
    dbfs_destination = (
        destination if destination.startswith("dbfs:") else f"dbfs:{destination}"
    )
    for filepath in glob.glob(src_pattern):
        cmd = f'databricks fs cp "{filepath}" {dbfs_destination} --overwrite'
        run_command(cmd)


def copy_directory_to_databricks_volume(source_dir: str, destination: str) -> None:
    """Uses the Databricks CLI to copy an entire directory recursively
    to a destination on a Databricks volume.
    """
    dbfs_destination = (
        destination if destination.startswith("dbfs:") else f"dbfs:{destination}"
    )
    cmd = f'databricks fs cp "{source_dir}" {dbfs_destination} --recursive --overwrite'
    run_command(cmd)


def copy_files_to_databricks_workspace(filepath: str, destination: str) -> None:
    """Uses the Databricks CLI to copy a file to a specified workspace destination."""
    cmd = f'databricks workspace import --file "{filepath}" --format RAW "{destination}" --overwrite'
    run_command(cmd)


def get_current_databricks_user() -> str:
    """
    Retrieves the username of the currently authenticated Databricks user.
    """

    result_obj = run_command_result(command="databricks current-user me")
    result = result_obj.output
    m = re.search(r'"userName"\s*:\s*"([^@"]+)', result)
    if m:
        return m.group(1)
    return "unknown"
