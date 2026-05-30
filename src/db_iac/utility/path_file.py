from typing import Any
from pathlib import Path
import json
import tomllib
from ruamel.yaml import YAML


def find_project_root(start_path: Path | None = None) -> Path:
    current = (start_path or Path.cwd()).resolve()

    for parent in [current] + list(current.parents):
        if (parent / "pyproject.toml").exists():
            return parent

    raise FileNotFoundError("Could not find project root (missing pyproject.toml)")


def read_variable_overrides(target: str = "dev") -> dict[str, Any]:
    """Read Databricks bundle variable-overrides.json for a target.

    Path: .databricks/bundle/{target}/variable-overrides.json
    """
    project_root = find_project_root()
    overrides_path = (
        project_root / ".databricks" / "bundle" / target / "variable-overrides.json"
    )

    if not overrides_path.exists():
        return {}

    with open(overrides_path, "r", encoding="utf-8") as f:
        return json.load(f)


def read_package_version(pyproject_path: str | Path | None = None) -> str:
    """Read the package version from pyproject.toml.

    Args:
        pyproject_path: Path to pyproject.toml, or None to auto-detect

    Returns:
        Package version string (e.g., "0.1.2")
    """
    if pyproject_path is None:
        pyproject_path = find_project_root() / "pyproject.toml"
    else:
        pyproject_path = Path(pyproject_path)

    with open(pyproject_path, mode="rb") as f:
        pyproject_dict = tomllib.load(f)

    return pyproject_dict["project"]["version"]


def read_yaml(file_path: str) -> dict[str, Any]:
    yaml_handler = YAML()
    yaml_handler.preserve_quotes = True
    yaml_handler.default_flow_style = False
    with open(file_path, "r", encoding="utf-8") as f:
        return yaml_handler.load(f)


def write_yaml(file_path: str, content: dict[str, Any]) -> None:
    yaml_handler = YAML()
    yaml_handler.preserve_quotes = True
    yaml_handler.default_flow_style = False
    yaml_handler.indent(mapping=2, sequence=2, offset=0)
    with open(file_path, "w", encoding="utf-8") as f:
        yaml_handler.dump(content, f)
