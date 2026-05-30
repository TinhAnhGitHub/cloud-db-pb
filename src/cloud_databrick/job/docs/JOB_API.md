# CSV Ingestion Job Documentation

## Overview

The CSV Ingestion Job processes uploaded CSV files from Unity Catalog Volumes, cleans the data, and creates Delta tables for the Data Analyst Agent to query.

## Flow

```
CSV Upload (App) → Volume Path → Job Trigger → Clean Data → Delta Table → Agent Query
```

## Job Configuration

| Parameter | Description | Source |
|-----------|-------------|--------|
| `catalog` | Unity Catalog catalog name | Bundle variable |
| `schema` | Unity Catalog schema name | Bundle variable |
| `volume_file_path` | Path to CSV in Volume | App upload |
| `user_id` | User who uploaded file | App session |

## Input (from App)

The app uploads a CSV file and triggers the job with:

```python
# App: Upload CSV to Volume
volume_path = f"/Volumes/{catalog}/{schema}/uploads/{filename}"

# App: Trigger job run
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
job_run = w.jobs.run_now(
    job_id=job_id, parameters={"volume_file_path": volume_path, "user_id": user_id}
)
```

## Processing Steps

### 1. Read CSV from Volume

- Read with header inference
- Auto-detect schema
- Extract metadata (row count, columns, dtypes)

### 2. Clean Data

- Remove rows where all columns are null
- Trim whitespace from string columns
- Remove duplicate rows
- Replace empty strings with null

### 3. Create Delta Table

- Generate unique table name: `data_analyst_uploaded_csv_{file_id_hash}`
- Save cleaned DataFrame as Delta table
- Update metadata tracking table

## Output (Return Value)

```python
{
    "file_id": "a1b2c3d4-uuid",
    "original_filename": "sales_data.csv",
    "row_count_original": 1000,
    "row_count_cleaned": 985,
    "rows_removed": 15,
    "delta_table_name": "data_analyst_uploaded_csv_a1b2c3d4",
    "delta_table_path": "catalog.schema.data_analyst_uploaded_csv_a1b2c3d4",
    "status": "success",
}
```

### Output Fields

| Field | Description | Usage |
|-------|-------------|-------|
| `file_id` | Unique identifier for this upload | Tracking |
| `original_filename` | Original CSV filename | Display to user |
| `row_count_original` | Rows in original CSV | Audit |
| `row_count_cleaned` | Rows after cleaning | Audit |
| `rows_removed` | Rows removed during cleaning | Quality metrics |
| `delta_table_name` | Short Delta table name | Internal reference |
| `delta_table_path` | Full UC path (catalog.schema.table) | **Pass to Agent** |
| `status` | Processing status | Error handling |

## Integration with App

### Upload Flow

```python
# 1. User uploads CSV via Streamlit
uploaded_file = st.file_uploader("Upload CSV")

# 2. Save to Volume
volume_path = save_to_volume(uploaded_file, user_id)

# 3. Trigger ingestion job
job_result = trigger_ingestion_job(volume_path, user_id)

# 4. Wait for completion and get delta_table_path
run_status = wait_for_job_completion(job_result.run_id)

# 5. Pass delta_table_path to Agent
agent_request = {
    "input": [{"role": "user", "content": "Analyze this data"}],
    "custom_inputs": {"selected_tables": [{"uc_table": run_status.delta_table_path}]},
}

# 6. Stream agent response
for chunk in client.predict_stream(
    endpoint="data_analyst_agent-dev", inputs=agent_request
):
    display_agent_response(chunk)
```

### Complete Example

```python
import streamlit as st
import mlflow.deployments
from databricks.sdk import WorkspaceClient

# Upload widget
uploaded_file = st.file_uploader("Upload your CSV", type=["csv"])

if uploaded_file and st.button("Process & Analyze"):
    # Step 1: Save to Volume
    w = WorkspaceClient()
    volume_path = f"/Volumes/catalog/schema/uploads/{uploaded_file.name}"

    # Save file (implementation depends on your Volume setup)
    with open(uploaded_file, "wb") as f:
        # Use dbutils or SDK to write to volume
        pass

    # Step 2: Trigger job
    job_id = "your-job-id"  # From bundle deployment
    run = w.jobs.run_now(
        job_id=job_id,
        parameters={
            "volume_file_path": volume_path,
            "user_id": st.session_state.user_id,
        },
    )

    # Step 3: Wait for completion
    with st.spinner("Processing CSV..."):
        while True:
            status = w.jobs.get_run(run.run_id)
            if status.status.state in ["SUCCESS", "FAILED"]:
                break
            time.sleep(2)

    if status.status.state == "SUCCESS":
        # Step 4: Get output (from job output or metadata table)
        delta_table_path = get_job_output(run.run_id)  # Implementation varies

        # Step 5: Ready for Agent
        st.success(f"Data ready! Table: {delta_table_path}")

        # Store in session for chat
        st.session_state.selected_table = delta_table_path

        # Step 6: Invoke Agent
        client = mlflow.deployments.get_deploy_client("databricks")

        user_query = st.chat_input("Ask about your data")
        if user_query:
            payload = {
                "input": [{"role": "user", "content": user_query}],
                "custom_inputs": {
                    "selected_tables": [{"uc_table": st.session_state.selected_table}]
                },
            }

            # Stream response
            response_container = st.empty()
            full_response = ""

            for chunk in client.predict_stream(
                endpoint="data_analyst_agent-dev", inputs=payload
            ):
                if chunk.get("type") == "response.output_item.done":
                    item = chunk.get("item", {})
                    if item.get("type") == "message":
                        for content in item.get("content", []):
                            if content.get("type") == "output_text":
                                full_response += content.get("text", "")
                                response_container.markdown(full_response)
```

## Metadata Tracking

The job maintains a metadata table `data_analyst_uploaded_csv` with:

| Column | Description |
|--------|-------------|
| `file_id` | Unique identifier |
| `user_id` | User who uploaded |
| `volume_path` | Source CSV path |
| `delta_table_path` | Created Delta table path |
| `row_count` | Number of rows |
| `columns` | Column names list |
| `status` | Processing status |
| `uploaded_at` | Upload timestamp |
| `processed_at` | Processing timestamp |
| `metadata` | Additional metadata (dtypes, etc.) |

## Error Handling

| Error | Cause | Resolution |
|-------|-------|------------|
| `FileNotFoundError` | CSV not in volume | Check upload path |
| `Schema inference failed` | Malformed CSV | Validate CSV format |
| `Write failed` | Permission issue | Check UC permissions |

## Job Deployment

```bash
# Deploy job via bundle
databricks bundle deploy --target dev

# Or via Python CLI
python scripts/functional/deploy.py deploy-job --target dev
```

Job uses **serverless compute** by default (no cluster management).

## Testing

```python
# Run job manually for testing
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
run = w.jobs.run_now(
    job_id="csv_ingestion_job_id",
    parameters={
        "volume_file_path": "/Volumes/catalog/schema/test/test_data.csv",
        "user_id": "test_user",
    },
)

# Check output
print(w.jobs.get_run_output(run.run_id))
```

## API Summary

| Endpoint | Method | Purpose |
|----------|--------|---------|
| Upload CSV | App → Volume | Store user file |
| Trigger Job | App → Databricks SDK | Start processing |
| Get Status | App → Databricks SDK | Monitor progress |
| Get Output | App → Job output/metadata | Get `delta_table_path` |
| Invoke Agent | App → Serving endpoint | Query processed data |
