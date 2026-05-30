# Data Analyst Agent Documentation

## Overview

The Data Analyst Agent is a LangGraph ReAct agent wrapped as an MLflow ResponsesAgent for Databricks serving. It enables natural language interaction with Delta tables in Unity Catalog, supporting SQL query generation, data analysis, and visualization.

## Capabilities

- **SQL Query Execution**: Query Delta tables with natural language prompts
- **Schema Exploration**: Understand table structure before querying
- **Data Analysis**: Perform pandas operations on query results
- **Visualization**: Create charts using matplotlib/seaborn
- **Security**: Only queries tables explicitly allowed in request context

## Tools

| Tool | Purpose | Output |
|------|---------|--------|
| `get_table_schema` | Get table metadata (columns, types, sample rows) | Schema dict with row count |
| `execute_sql` | Execute SQL query on allowed tables | Max 100 rows for display |
| `sql_to_dataframe` | Register SQL result as pandas DataFrame | DataFrame registered as `{df_name}_df` |
| `execute_code` | Run Python with pandas/matplotlib/seaborn | Result, DataFrame, or images |

## Input Format

### Request Structure (Dict)

```python
request_dict = {
    "input": [{"role": "user", "content": "Your question about the data"}],
    "custom_inputs": {
        "selected_tables": [{"uc_table": "catalog.schema.table_name"}],
        "filters": {"column": "value"},  # Optional pre-applied filters
        "user_role": "analyst",  # Optional user context
        "metadata": {},  # Optional additional context
    },
}
```

### Key Fields

| Field | Required | Description |
|-------|----------|-------------|
| `input` | Yes | List of message dicts with `role` and `content` |
| `custom_inputs.selected_tables` | Yes | List of allowed UC tables (catalog.schema.table format) |
| `custom_inputs.filters` | No | Pre-applied filters to mention in context |
| `custom_inputs.user_role` | No | User role for context |
| `custom_inputs.metadata` | No | Additional context passed to agent |

## Streaming Output Format

The agent streams events via `predict_stream()`. Each event has:

- `type`: Event type string
- `item`: The output item (varies by type)
- `id`: Unique event identifier

### Event Types

| Type | Description | Item Content |
|------|-------------|--------------|
| `response.output_item.added` | New output item started | Item metadata |
| `response.output_item.delta` | Streaming text chunk | Partial text content |
| `response.output_item.done` | Output item complete | Full item with content |

### Example Streaming Output

#### 1. Agent Message (Text Response)

```python
{
    "type": "response.output_item.done",
    "item": {
        "id": "lc_run--<REDACTED_UUID>-0",
        "content": [
            {
                "text": "I'll examine the schema of the selected table for you.",
                "type": "output_text",
                "annotations": [],
            }
        ],
        "role": "assistant",
        "type": "message",
    },
    "id": "<REDACTED_UUID>",
}
```

#### 2. Tool Call (get_table_schema)

```python
{
    "type": "response.output_item.done",
    "item": {
        "name": "get_table_schema",
        "id": "toolu_bdrk_01XcqQqdhxW2nqTHWvwTh7uA",
        "type": "function_call",
        "call_id": "toolu_bdrk_01XcqQqdhxW2nqTHWvwTh7uA",
        "arguments": '{"table_name": "ae_eco_datacatalog_dev.kfv.cleaned_244baf5e34e4"}',
    },
    "id": "<REDACTED_UUID>",
}
```

#### 3. Tool Output (Schema Result)

```python
{
    "type": "response.output_item.done",
    "item": {
        "type": "function_call_output",
        "call_id": "toolu_bdrk_01XcqQqdhxW2nqTHWvwTh7uA",
        "output": """{
            "table_name": "ae_eco_datacatalog_dev.kfv.cleaned_244baf5e34e4",
            "schema": [
                {"col_name": "ID", "data_type": "int", "comment": null},
                {"col_name": "Name", "data_type": "string", "comment": null},
                {"col_name": "Age", "data_type": "int", "comment": null},
                {"col_name": "Department", "data_type": "string", "comment": null},
                {"col_name": "Salary", "data_type": "int", "comment": null}
            ],
            "sample_rows": [
                {"ID": 3, "Name": "Charlie", "Age": 22, "Department": "Finance", "Salary": 60000},
                {"ID": 1, "Name": "Alice", "Age": 25, "Department": "HR", "Salary": 50000},
                {"ID": 2, "Name": "Bob", "Age": 30, "Department": "IT", "Salary": 70000},
                {"ID": 5, "Name": "Emma", "Age": 28, "Department": "Sales", "Salary": 55000},
                {"ID": 4, "Name": "David", "Age": 35, "Department": "Marketing", "Salary": 65000}
            ],
            "row_count": 5,
            "error": null
        }""",
    },
    "id": "<REDACTED_UUID>",
}
```

#### 4. Final Response (Formatted Output)

```python
{
    "type": "response.output_item.done",
    "item": {
        "id": "lc_run--<REDACTED_UUID>-0",
        "content": [
            {
                "text": """## Table Schema

**Table:** `ae_eco_datacatalog_dev.kfv.cleaned_244baf5e34e4`

**Total Rows:** 5

### Columns:

| Column Name | Data Type | Description |
|-------------|-----------|-------------|
| **ID** | int | Employee identifier |
| **Name** | string | Employee name |
| **Age** | int | Employee age |
| **Department** | string | Department name |
| **Salary** | int | Employee salary |

### Sample Data:
...
This appears to be an employee dataset containing basic information about 5 employees.""",
                "type": "output_text",
                "annotations": [],
            }
        ],
        "role": "assistant",
        "type": "message",
    },
    "id": "<REDACTED_UUID>",
    "databricks_output": {
        "app_version_id": "models:/ae_eco_datacatalog_dev.kfv.data_analyst_agent/2",
        "databricks_request_id": "<REDACTED_UUID>",
    },
}
```

## Invocation Methods

### Method 1: Serving Endpoint (Recommended for Apps)

```python
import mlflow.deployments

client = mlflow.deployments.get_deploy_client("databricks")

payload = {
    "input": [{"role": "user", "content": "What is the schema of the table?"}],
    "custom_inputs": {
        "selected_tables": [
            {"uc_table": "ae_eco_datacatalog_dev.kfv.cleaned_244baf5e34e4"}
        ]
    },
}

# Streaming version
for chunk in client.predict_stream(endpoint="data_analyst_agent-dev", inputs=payload):
    # Parse chunk based on type
    if chunk.get("type") == "response.output_item.done":
        item = chunk.get("item", {})
        if item.get("type") == "message":
            # Agent text response
            content = item.get("content", [])
            for c in content:
                if c.get("type") == "output_text":
                    print(c.get("text"))
        elif item.get("type") == "function_call":
            # Tool call
            print(f"Tool: {item.get('name')}")
            print(f"Args: {item.get('arguments')}")
        elif item.get("type") == "function_call_output":
            # Tool result
            print(f"Output: {item.get('output')}")
```

### Method 2: Direct Model Load (Databricks Notebook)

```python
import mlflow

# Install wheel first
%pip install /Volumes/ae_eco_datacatalog_dev/cloud_databrick/wheels/cloud_databrick-xxx.whl
dbutils.library.restartPython()

# Load model
model_uri = "models:/ae_eco_datacatalog_dev.kfv.data_analyst_agent/2"
model = mlflow.pyfunc.load_model(model_uri)

# Invoke (use dict, NOT ResponsesAgentRequest)
request_dict = {
    "input": [{"role": "user", "content": "Show top 10 rows"}],
    "custom_inputs": {
        "selected_tables": [{"uc_table": "catalog.schema.table"}]
    }
}

# Streaming
for event in model.predict_stream(request_dict):
    print(f"[{event.type}]")
    if hasattr(event, 'item'):
        print(event.item)
```

## Request Flow (How Agent Knows Tables)

1. **Request arrives with `custom_inputs.selected_tables`**
1. **`RuntimeRequestConfig.from_custom_inputs()` parses the config**
1. **`to_context_message()` generates: "Selected tables: catalog.schema.table"**
1. **Context prepended as SYSTEM message** - LLM sees available tables
1. **`set_runtime_request_context()` stores allowed tables**
1. **Tools validate queries against `allowed_uc_tables`** - Security enforcement

## Security

- Agent can **only** query tables listed in `selected_tables`
- SQL tools reject queries on unauthorized tables
- Code execution restricted: no `os`, `sys`, `subprocess`, `socket`, etc.
- DataFrame operations limited to registered DataFrames

## Example Queries

| User Query | Agent Behavior |
|------------|----------------|
| "Show table schema" | Calls `get_table_schema`, formats response |
| "Top 10 rows" | Calls `execute_sql` with LIMIT 10 |
| "Average salary by department" | SQL aggregation, returns formatted table |
| "Create bar chart of sales" | `sql_to_dataframe` → `execute_code` with matplotlib |
| "Filter rows where age > 25" | SQL WHERE clause, returns filtered data |
| "Statistical summary" | `sql_to_dataframe` → pandas `.describe()` |

## MLflow Tracing

Enable tracing for debugging:

```python
import mlflow

mlflow.set_experiment("/Shared/agent_traces")

with mlflow.start_run():

    @mlflow.trace(name="agent_predict")
    def call_agent(req):
        return model.predict(req)

    response = call_agent(request_dict)

# View traces
display(mlflow.search_traces())
```

Traces capture:

- Tool calls with arguments
- SQL queries executed
- Code execution results
- Token usage per step
