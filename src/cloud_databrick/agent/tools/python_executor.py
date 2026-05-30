"""Pandas/matplotlib code execution for the data analyst agent."""

import ast
import base64
import builtins as _builtins
import contextlib
import io
import os
import traceback
from typing import Any, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from loguru import logger
from PIL import Image

from cloud_databrick.agent.config.constants import IMAGE_VOLUME_TABLE_NAME


def _dataframe_to_react_table(
    dataframe: pd.DataFrame, max_records: int = 100
) -> dict[str, Any]:
    """Return a React-friendly table payload."""
    return {
        "type": "dataframe",
        "columns": [str(column) for column in dataframe.columns],
        "records": dataframe.head(max_records).to_dict(orient="records"),
        "shape": [int(dataframe.shape[0]), int(dataframe.shape[1])],
        "dtypes": {
            str(column): str(dtype) for column, dtype in dataframe.dtypes.items()
        },
        "truncated": len(dataframe) > max_records,
        "max_records": max_records,
    }


def _image_to_base64(image: Image.Image) -> str:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    image_bytes = buffer.getvalue()
    buffer.close()
    return base64.b64encode(image_bytes).decode("ascii")


def _build_image_volume_base_path() -> str | None:
    """Build the UC volume base directory for saving images.

    Path format: /Volumes/{catalog}/{schema}/{volume}/{user_id}/{session_id}/
    Returns None if required context is missing.
    """
    from cloud_databrick.agent.runtime.context import get_runtime_request_context

    runtime_request = get_runtime_request_context()

    catalog = os.getenv("CATALOG_NAME", "")
    schema = os.getenv("SCHEMA_NAME", "")
    volume = os.getenv("IMAGE_VOLUME", IMAGE_VOLUME_TABLE_NAME)

    if not all([catalog, schema, volume]):
        logger.debug(
            "Missing catalog/schema/volume env vars, cannot build image volume path"
        )
        return None

    user_id = getattr(runtime_request, "user_id", None) if runtime_request else None
    session_id = (
        getattr(runtime_request, "conversation_id", None) if runtime_request else None
    )
    user_id = user_id or "anonymous"
    session_id = session_id or "default"

    return f"/Volumes/{catalog}/{schema}/{volume}/{user_id}/{session_id}"


def _save_image_to_volume(image_bytes: bytes, volume_path: str) -> str | None:
    """Save image bytes to a Databricks UC volume using the SDK Files API.

    Authenticates via the service principal token from sql_util and the
    WORKSPACE_URL environment variable.
    Returns the volume_path on success, None on failure.
    """
    try:
        from databricks.sdk import WorkspaceClient
        from cloud_databrick.agent.utils.sql_util import get_service_principal_token

        host = os.environ.get("WORKSPACE_URL")
        if not host:
            logger.warning("WORKSPACE_URL env var not set, cannot save image to volume")
            return None

        token = get_service_principal_token()
        ws = WorkspaceClient(host=host, token=token)
        parent_dir = "/".join(volume_path.split("/")[:-1])
        try:
            ws.files.create_directory(parent_dir)
        except Exception:
            pass

        ws.files.upload(
            file_path=volume_path, contents=io.BytesIO(image_bytes), overwrite=True
        )
        logger.info(f"Image saved to volume: {volume_path}")
        return volume_path
    except Exception as exc:
        logger.warning(f"Failed to save image to volume '{volume_path}': {exc}")
        return None


class CodeEnv:
    """Controlled pandas/matplotlib/seaborn execution environment."""

    def __init__(
        self,
        allow_full_builtins: bool = False,
        forbid_imports: Optional[list[str]] = None,
    ):
        self.forbid_imports = set(
            forbid_imports or ["os", "sys", "subprocess", "socket", "shutil", "pathlib"]
        )
        self.allow_full_builtins = allow_full_builtins
        safe_names = [
            "__import__",  # Required for import statements (filtered by _check_forbidden_imports)
            "abs",
            "all",
            "any",
            "bool",
            "bytes",
            "chr",
            "dict",
            "float",
            "int",
            "len",
            "list",
            "max",
            "min",
            "print",
            "range",
            "sum",
            "zip",
            "enumerate",
            "map",
            "filter",
            "sorted",
            "str",
            "tuple",
            "type",
            "isinstance",
            "round",
            "repr",
            "set",
            "slice",
        ]
        self._safe_builtins = {
            name: getattr(_builtins, name)
            for name in safe_names
            if hasattr(_builtins, name)
        }

    def _check_forbidden_imports(self, tree: ast.AST) -> None:
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [name.name for name in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module] if node.module else []
            else:
                continue

            for name in names:
                root = name.split(".")[0]
                if root in self.forbid_imports:
                    raise ValueError(f"Import of forbidden module: {root}")

    def _find_top_level_function_call(self, tree: ast.Module) -> ast.Call | None:
        function_names = {
            node.name for node in tree.body if isinstance(node, ast.FunctionDef)
        }
        for node in tree.body:
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                func = node.value.func
                if isinstance(func, ast.Name) and func.id in function_names:
                    return node.value
        return None

    def _last_expr_to_assign(self, tree: ast.Module) -> ast.Module:
        body = list(tree.body)
        last_idx = None
        for index in range(len(body) - 1, -1, -1):
            node = body[index]
            if (
                isinstance(node, ast.Expr)
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            ):
                continue
            if isinstance(node, ast.Expr):
                last_idx = index
                break

        if last_idx is None:
            return tree

        body[last_idx] = ast.Assign(
            targets=[ast.Name(id="__result__", ctx=ast.Store())],
            value=body[last_idx].value,  # type:ignore
        )
        transformed = ast.Module(body=body, type_ignores=[])
        ast.fix_missing_locations(transformed)
        return transformed

    def _build_exec_globals(
        self, dataframes: dict[str, pd.DataFrame]
    ) -> dict[str, Any]:
        globals_dict: dict[str, Any] = {
            "pd": pd,
            "np": np,
            "plt": plt,
            "sns": sns,
            "matplotlib": matplotlib,
            "Image": Image,
            **dataframes,
        }
        globals_dict["__builtins__"] = (
            _builtins if self.allow_full_builtins else dict(self._safe_builtins)
        )
        return globals_dict

    def _capture_figures(self) -> list[dict[str, Any]]:
        images: list[dict[str, Any]] = []
        for figure_number in plt.get_fignums():
            figure = plt.figure(figure_number)
            buffer = io.BytesIO()
            figure.savefig(buffer, format="png", dpi=200, bbox_inches="tight")
            buffer.seek(0)
            image_bytes = buffer.getvalue()
            buffer.close()

            axes_metadata = [
                {
                    "title": axis.get_title(),
                    "xlabel": axis.get_xlabel(),
                    "ylabel": axis.get_ylabel(),
                }
                for axis in figure.axes
            ]
            image_base64 = base64.b64encode(image_bytes).decode("ascii")
            images.append(
                {
                    "type": "image",
                    "mime_type": "image/png",
                    "encoding": "base64",
                    "data": image_base64,
                    "data_url": f"data:image/png;base64,{image_base64}",
                    "title": ", ".join(
                        {meta["title"] for meta in axes_metadata if meta["title"]}
                    ),
                    "xlabel": ", ".join(
                        {meta["xlabel"] for meta in axes_metadata if meta["xlabel"]}
                    ),
                    "ylabel": ", ".join(
                        {meta["ylabel"] for meta in axes_metadata if meta["ylabel"]}
                    ),
                    "raw_bytes": image_bytes,
                }
            )

        plt.close("all")
        return images

    def execute(self, code: str, dataframes: dict[str, pd.DataFrame]) -> dict[str, Any]:
        stdout_buffer = io.StringIO()
        stderr_buffer = io.StringIO()

        try:
            tree = ast.parse(code)
            self._check_forbidden_imports(tree)
        except Exception as exc:
            return {
                "success": False,
                "stdout": "",
                "stderr": str(exc),
                "traceback": traceback.format_exc(),
                "result": None,
                "dataframe": None,
                "images": [],
                "error": str(exc),
            }

        exec_globals = self._build_exec_globals(dataframes)
        func_call = self._find_top_level_function_call(tree)

        try:
            plt.clf()
            plt.close("all")
            with (
                contextlib.redirect_stdout(stdout_buffer),
                contextlib.redirect_stderr(stderr_buffer),
            ):
                if func_call is not None:
                    setup_body = [
                        node
                        for node in tree.body
                        if isinstance(
                            node,
                            (
                                ast.Import,
                                ast.ImportFrom,
                                ast.FunctionDef,
                                ast.Assign,
                                ast.AnnAssign,
                            ),
                        )
                    ]
                    module_setup = ast.Module(body=setup_body, type_ignores=[])  # type:ignore
                    ast.fix_missing_locations(module_setup)
                    exec(compile(module_setup, "<agent-code>", "exec"), exec_globals)  # noqa: S102

                    module_call = ast.Module(
                        body=[
                            ast.Assign(
                                targets=[ast.Name(id="__result__", ctx=ast.Store())],
                                value=func_call,
                            )
                        ],
                        type_ignores=[],
                    )
                    ast.fix_missing_locations(module_call)
                    exec(compile(module_call, "<agent-code>", "exec"), exec_globals)  # noqa: S102
                else:
                    transformed = self._last_expr_to_assign(tree)
                    exec(compile(transformed, "<agent-code>", "exec"), exec_globals)  # noqa: S102
        except Exception as exc:
            stderr_buffer.write(traceback.format_exc())
            plt.close("all")
            return {
                "success": False,
                "stdout": stdout_buffer.getvalue(),
                "stderr": stderr_buffer.getvalue(),
                "traceback": traceback.format_exc(),
                "result": None,
                "dataframe": None,
                "images": [],
                "error": str(exc),
            }

        result_obj = exec_globals.get("__result__")
        dataframe_payload = (
            _dataframe_to_react_table(result_obj)
            if isinstance(result_obj, pd.DataFrame)
            else None
        )
        result_payload = (
            None
            if dataframe_payload
            else repr(result_obj)
            if result_obj is not None
            else None
        )

        return {
            "success": True,
            "stdout": stdout_buffer.getvalue(),
            "stderr": stderr_buffer.getvalue(),
            "traceback": None,
            "result": result_payload,
            "dataframe": dataframe_payload,
            "images": self._capture_figures(),
            "available_dataframes": list(dataframes.keys()),
            "error": None,
        }


def execute_code_impl(code: str, image_name: str | None = None) -> dict[str, Any]:
    """Execute agent-generated pandas/matplotlib code against registered DataFrames."""
    from cloud_databrick.agent.runtime.context import get_dataframe_registry

    dataframes = get_dataframe_registry()

    if not dataframes:
        return {
            "success": False,
            "stdout": "",
            "stderr": "No DataFrames are available. Use sql_to_dataframe first.",
            "traceback": None,
            "result": None,
            "dataframe": None,
            "images": [],
            "image_paths": [],
            "available_dataframes": [],
            "error": "No DataFrames are available. Use sql_to_dataframe first.",
        }

    result = CodeEnv().execute(code=code, dataframes=dataframes)

    image_paths: list[str] = []
    volume_base_path = _build_image_volume_base_path()

    if volume_base_path and result.get("images"):
        for idx, img in enumerate(result["images"]):
            if idx == 0:
                filename = f"{image_name}.png" if image_name else "visualization_1.png"
            else:
                filename = (
                    f"{image_name}_{idx + 1}.png"
                    if image_name
                    else f"visualization_{idx + 1}.png"
                )

            volume_path = f"{volume_base_path}/{filename}"
            raw_bytes = img.pop("raw_bytes", None)

            if raw_bytes:
                saved_path = _save_image_to_volume(raw_bytes, volume_path)
                if saved_path:
                    image_paths.append(saved_path)

    result["image_paths"] = image_paths

    if image_paths:
        result.pop("images", None)

    return result
