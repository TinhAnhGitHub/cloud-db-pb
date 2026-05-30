"""LangGraph ReAct Agent for Data Analysis."""

import os
from typing import Any

from databricks_langchain import ChatDatabricks
from langchain.agents import create_agent
from loguru import logger
from cloud_databrick.agent.executor.prompts import DEFAULT_SYSTEM_PROMPT
from cloud_databrick.agent.tools import ALL_TOOLS


def create_data_analyst_agent(
    endpoint_name: str | None = None,
    system_prompt: str | None = None,
    checkpointer: Any = None,
):
    """Create a LangGraph ReAct agent for data analysis."""
    endpoint_name = endpoint_name or os.environ.get(
        "LLM_ENDPOINT_NAME", "databricks-claude-3-7-sonnet"
    )
    system_prompt = system_prompt or os.environ.get(
        "SYSTEM_PROMPT", DEFAULT_SYSTEM_PROMPT
    )
    logger.info(f"Creating Data Analyst Agent with endpoint '{endpoint_name}'")

    llm = ChatDatabricks(model=endpoint_name)

    return create_agent(
        llm,
        tools=ALL_TOOLS,
        system_prompt=system_prompt,
        checkpointer=checkpointer,
    )
