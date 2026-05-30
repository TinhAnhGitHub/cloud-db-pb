# Cloud Databricks Data Analyst Agent POC

A Databricks-based application with a Streamlit frontend for CSV upload and a LangGraph-powered Data Analyst Agent for SQL query generation and visualization.

## Project Structure

```txt
cloud-databrick/
  ├── src/
  │   ├── db_iac/                   # Infrastructure & Deployment Tooling (NOT in runtime wheel)
  │   │   ├── command/
  │   │   │   ├── deployment_db_command.py   # Deployment orchestrator
  │   │   │   ├── storage_db_command.py      # Volume operations
  │   │   │   ├── info_db_command.py         # User info utilities
  │   │   │   └── secret_db_command.py       # Secret management
  │   │   ├── schema/
  │   │   │   ├── app_deploy_schema.py       # App deployment schema
  │   │   │   ├── model_deploy_schema.py     # Model/agent deployment schema
  │   │   │   └── job_deploy_schema.py       # Job deployment schema
  │   │   └── utility/
  │   │       ├── run_cmd.py                 # CLI execution helpers
  │   │       └── path_file.py               # Path utilities
  │   │
  │   └── cloud_databrick/         # Runtime Application (packaged into wheel)
  │       ├── agent/                # Data Analyst Agent (LangGraph ReAct)
  │       │   ├── config/
  │       │   │   ├── config.yaml          # Model deployment config
  │       │   │   ├── models.py            # Config models (RuntimeRequestConfig)
  │       │   │   ├── loader.py            # Config loader
  │       │   │   └── constants.py         # Agent constants
  │       │   ├── executor/
  │       │   │   ├── response_agent.py    # ResponsesAgent MLflow pyfunc wrapper
  │       │   │   ├── langgraph_agent.py   # LangGraph ReAct agent creation
  │       │   │   └── prompts.py           # Agent prompt templates
  │       │   ├── runtime/
  │       │   │   └── context.py           # Per-request table registry
  │       │   ├── tools/
  │       │   │   ├── sql_executor.py      # execute_sql, sql_to_dataframe tools
  │       │   │   └── python_executor.py   # execute_code tool
  │       │   ├── utils/
  │       │   │   └── sql_util.py          # SQL validation utilities
  │       │   ├── docs/
  │       │   │   └── AGENT_API.md         # Agent API documentation
  │       │   ├── log_model.py             # MLflow model logging entry point
  │       │   └── README.md                # Agent documentation
  │       │
  │       ├── app/                  # Streamlit App
  │       │   ├── app.py                   # Main Streamlit application
  │       │   ├── backend.py               # Chat backend (agent invocation)
  │       │   ├── config.py                # App config
  │       │   └── components/
  │       │       ├── upload.py            # CSV upload component
  │       │       └── selector.py          # Table selection component
  │       │
  │       ├── job/                  # Batch Ingestion Jobs
  │       │   ├── entrypoint.py            # Job entry point
  │       │   ├── processor.py             # CSV-to-Delta processing
  │       │   ├── utility.py               # Job utilities
  │       │   └── docs/
  │       │       └── JOB_API.md           # Job API documentation
  │       │
  │       ├── tests/                # Test Suite
  │       │   ├── conftest.py              # MLflow mocking for local tests
  │       │   ├── integration/             # Integration tests (Databricks Connect)
  │       │   └── unit/                    # Unit tests (mocked Spark)
  │       │
  │       └── shared/               # Shared utilities
  │           ├── config.py                # UC catalog, schema, paths
  │           └── constants.py             # Shared constants
  │
  ├── scripts/
  │   ├── bash/                     # Bash deployment wrappers
  │   │   ├── deploy-all.sh               # Deploy all components
  │   │   ├── deploy-agent.sh             # Deploy agent model
  │   │   ├── deploy-app.sh               # Deploy Streamlit app
  │   │   ├── deploy-job.sh               # Deploy batch job
  │   │   └── clean.sh                    # Clean deployment artifacts
  │   └── functional/               # Python CLI tools
  │       ├── deploy.py                   # Deployment orchestrator
  │       └── test_unit.py                # Unit test runner
  │
  ├── resources/
  │   ├── agent/
  │   │   ├── deploy.yaml                 # Agent deployment job (serverless)
  │   │   └── test.yaml                   # Agent test job
  │   ├── app/
  │   │   └── deploy.yaml                 # Streamlit app deployment
  │   └── job/
  │   │   ├── deploy.yaml                 # Batch job (serverless)
  │   │   └── deploy_cluster.yaml         # Batch job (cluster-based)
  │
  ├── databricks.yml               # Main Databricks bundle config
  ├── pyproject.toml               # Project config & entry points
  ├── build_version.txt            # Auto-generated build counter
  └── .env.example                 # Environment variables template
```

## Functional Requirements

1. **CSV Upload** - Drag-and-drop or button upload for CSV files
1. **Table Selection** - Select uploaded tables for analysis (cannot drop CSV into chat)
1. **Chat Interface** - Text input with streaming responses and multi-turn conversation
1. **Data Analyst Agent** - Query selected data, generate SQL, create visualizations
1. **Chart/Table Display** - Render charts and tables in chat interface
1. **Multi-step Reasoning** - Show query generation, execution, and analysis steps

## Quick Start

### Prerequisites

- Databricks CLI configured with profile
- Python 3.10+ with `uv` package manager
- Databricks Connect (for integration tests)

### Deployment

```bash
# Deploy all components
./scripts/bash/deploy-all.sh --profile=TA

# Or deploy individually
./scripts/bash/deploy-agent.sh --profile=TA   # Agent model
./scripts/bash/deploy-app.sh --profile=TA     # Streamlit app
./scripts/bash/deploy-job.sh --profile=TA     # Batch job

# Clean artifacts
./scripts/bash/clean.sh
```

### Testing

```bash
# Unit tests (local, mocked Spark)
python scripts/functional/test_unit.py

# Integration tests (requires Databricks Connect)
pytest -m integration --pyargs cloud_databrick.tests

# With coverage
python scripts/functional/test_unit.py --cov
```

## Agent Tools

The LangGraph agent has four tools:

| Tool | Description |
|------|-------------|
| `execute_sql` | Query Delta tables, returns max 100 rows |
| `sql_to_dataframe` | Register SQL result as pandas DataFrame (max 10,000 rows) |
| `get_table_schema` | Get column types, sample rows, row count |
| `execute_code` | Run Python with pandas/matplotlib/seaborn |

## Entry Points

| Entry Point | Function |
|-------------|----------|
| `run_ingestion` | Batch job entry point |
| `deploy_agent` | MLflow model logging |
| `data_analyst_agent_test_integration` | Integration test runner |
| `data_analyst_agent_test_unit` | Unit test runner |

## Documentation

- [CLAUDE.md](CLAUDE.md) - Claude Code guidance
- [AGENTS.md](AGENTS.md) - Agent architecture details
- [AGENT_API.md](src/cloud_databrick/agent/docs/AGENT_API.md) - Agent API reference
- [JOB_API.md](src/cloud_databrick/job/docs/JOB_API.md) - Job API reference
