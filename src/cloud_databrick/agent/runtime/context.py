"""Request-scoped runtime context shared across agent tools."""

import contextvars
from contextvars import Token

import pandas as pd

from cloud_databrick.agent.config.models import RuntimeRequestConfig


_RUNTIME_REQUEST_CONTEXT: contextvars.ContextVar[RuntimeRequestConfig | None] = (
    contextvars.ContextVar("runtime_request_context", default=None)
)
_DATAFRAME_REGISTRY_CONTEXT: contextvars.ContextVar[dict[str, pd.DataFrame] | None] = (
    contextvars.ContextVar("dataframe_registry_context", default=None)
)


def set_runtime_request_context(config: RuntimeRequestConfig) -> Token:
    """Store request-scoped runtime config for tool execution."""
    return _RUNTIME_REQUEST_CONTEXT.set(config)


def reset_runtime_request_context(token: Token) -> None:
    """Reset request-scoped runtime config after tool execution completes."""
    _RUNTIME_REQUEST_CONTEXT.reset(token)


def get_runtime_request_context() -> RuntimeRequestConfig | None:
    """Read the current request-scoped runtime config for tools."""
    return _RUNTIME_REQUEST_CONTEXT.get()


def set_dataframe_registry(registry: dict[str, pd.DataFrame] | None = None) -> Token:
    """Create or set request-scoped DataFrame registry for tool execution."""
    return _DATAFRAME_REGISTRY_CONTEXT.set(registry or {})


def reset_dataframe_registry(token: Token) -> None:
    """Reset request-scoped DataFrame registry after tool execution completes."""
    _DATAFRAME_REGISTRY_CONTEXT.reset(token)


def get_dataframe_registry() -> dict[str, pd.DataFrame]:
    """Read the current request-scoped DataFrame registry."""
    registry = _DATAFRAME_REGISTRY_CONTEXT.get()
    if registry is None:
        registry = {}
        _DATAFRAME_REGISTRY_CONTEXT.set(registry)
    return registry


def register_dataframe(name: str, dataframe: pd.DataFrame) -> str:
    """Register a DataFrame and return the variable name available to code tools."""
    variable_name = name if name.endswith("_df") else f"{name}_df"
    get_dataframe_registry()[variable_name] = dataframe
    return variable_name
