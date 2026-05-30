# Agent

## Package Layout

```text
agent/
	config/
		__init__.py
		models.py
		loader.py
		config.yaml
	executor/
		__init__.py
		langgraph_agent.py
		prompts.py
	serving/
		__init__.py
		response_agent.py
		log_model.py
	runtime/
		__init__.py
		context.py
	tools/
		__init__.py
		sql_executor.py
		python_executor.py
	docs/
	__init__.py
```

## Responsibilities

- `config/`: deployment config models, request config models, and YAML loading
- `executor/`: LangGraph agent construction and prompts
- `serving/`: MLflow ResponsesAgent wrapper and deployment entrypoint
- `runtime/`: request-scoped context and DataFrame registry
- `tools/`: tool definitions and execution logic used by the agent
