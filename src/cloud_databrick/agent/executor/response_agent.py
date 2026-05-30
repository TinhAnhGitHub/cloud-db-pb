"""ResponsesAgent wrapper for LangGraph Data Analyst Agent."""

import os
import yaml
from collections.abc import Generator
from typing import Any, cast

from loguru import logger
import mlflow
from mlflow.models import set_model
from mlflow.pyfunc.model import ResponsesAgent
from mlflow.types.responses import (
    ResponsesAgentRequest,
    ResponsesAgentResponse,
    ResponsesAgentStreamEvent,
    output_to_responses_items_stream,
    to_chat_completions_input,
)

from cloud_databrick.agent.config.models import RuntimeRequestConfig
from cloud_databrick.agent.executor.langgraph_agent import create_data_analyst_agent
from cloud_databrick.agent.executor.prompts import DEFAULT_SYSTEM_PROMPT
from cloud_databrick.agent.runtime.context import (
    reset_dataframe_registry,
    reset_runtime_request_context,
    set_dataframe_registry,
    set_runtime_request_context,
)

from cloud_databrick.agent.config.models import CONFIG_YAML_PATH


class DataAnalystResponsesAgent(ResponsesAgent):
    """MLflow ResponsesAgent wrapper for LangGraph Data Analyst Agent."""

    def __init__(self, agent):
        self.agent = agent
        self.catalog = None
        self.schema = None
        self.image_volume = None
        self.max_dataframe_rows = 10000

    def load_context(self, context):
        """Called when model is loaded for serving."""
        model_config = context.model_config or {}

        env_vars = model_config.get("env_vars", {})
        for key, value in env_vars.items():
            if value:
                os.environ[key] = value

        self.catalog = model_config.get("catalog")
        self.schema = model_config.get("schema")
        self.image_volume = model_config.get("image_volume", "data_analyst_images")

        os.environ["CATALOG_NAME"] = self.catalog or ""
        os.environ["SCHEMA_NAME"] = self.schema or ""
        os.environ["IMAGE_VOLUME"] = self.image_volume

        self.max_dataframe_rows = int(model_config.get("max_dataframe_rows", 10000))
        logger.info(
            f"Context loaded: catalog={self.catalog}, schema={self.schema}, "
            f"max_dataframe_rows={self.max_dataframe_rows}, env_vars_count={len(env_vars)}"
        )

    def _build_context_message(self, custom_inputs: dict[str, Any]) -> str:
        runtime_request = RuntimeRequestConfig.from_custom_inputs(custom_inputs)
        return runtime_request.to_context_message()

    def _enrich_messages(
        self,
        input_messages: list,
        custom_inputs: dict[str, Any],
    ) -> list[dict]:
        messages = to_chat_completions_input([i.model_dump() for i in input_messages])
        context_str = self._build_context_message(custom_inputs)

        if not context_str:
            return messages

        if messages and messages[0]["role"] == "system":
            messages[0] = {
                "role": "system",
                "content": messages[0]["content"] + "\n\n" + context_str,
            }
        else:
            messages = [{"role": "system", "content": context_str}, *messages]

        return messages

    def predict(self, request: ResponsesAgentRequest) -> ResponsesAgentResponse:
        outputs = [
            getattr(event, "item")
            for event in self.predict_stream(request)
            if event.type == "response.output_item.done" and hasattr(event, "item")
        ]
        return ResponsesAgentResponse(
            output=outputs, custom_outputs=request.custom_inputs
        )

    def predict_stream(
        self,
        request: ResponsesAgentRequest,
    ) -> Generator[ResponsesAgentStreamEvent, None, None]:
        custom_inputs = request.custom_inputs or {}
        runtime_request = RuntimeRequestConfig.from_custom_inputs(custom_inputs)
        runtime_request.max_dataframe_rows = self.max_dataframe_rows
        runtime_request.image_volume = self.image_volume

        dataframe_registry_token = set_dataframe_registry()
        context_token = set_runtime_request_context(runtime_request)

        enriched_messages = self._enrich_messages(request.input, custom_inputs)
        stream_input = {"messages": enriched_messages}

        try:
            for _stream_idx, events in self.agent.stream(
                stream_input,
                stream_mode=["updates"],
            ):
                event_map = cast(dict[str, Any], events)
                for _node_name, node_data in event_map.items():
                    if "messages" in node_data:
                        yield from output_to_responses_items_stream(
                            node_data["messages"]
                        )
        except Exception as e:
            logger.exception(f"Exception during agent streaming: {e}")
            raise
        finally:
            reset_dataframe_registry(dataframe_registry_token)
            reset_runtime_request_context(context_token)


with open(CONFIG_YAML_PATH, encoding="utf-8") as file:
    config_dict = yaml.safe_load(file) or {}

llm_endpoint = config_dict["llm_endpoint"]
system_prompt = config_dict.get("system_prompt", DEFAULT_SYSTEM_PROMPT)

logger.info("Enabling MLflow langchain autologging")
mlflow.langchain.autolog()
langgraph_agent = create_data_analyst_agent(
    endpoint_name=llm_endpoint,
    system_prompt=system_prompt,
)

logger.info(
    "Instantiating DataAnalystResponsesAgent as 'agent' for MLflow model registration"
)
agent = DataAnalystResponsesAgent(langgraph_agent)
set_model(agent)
logger.success("DataAnalystResponsesAgent registered as MLflow model")
