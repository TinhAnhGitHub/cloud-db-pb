"""Data Analyst Agent tool definitions."""

from typing import Any

import mlflow
from langchain_core.tools import tool
from mlflow.entities import SpanType

from cloud_databrick.agent.tools.python_executor import execute_code_impl
from cloud_databrick.agent.tools.sql_executor import (
    execute_sql_impl,
    get_table_schema_impl,
    sql_to_dataframe_impl,
)


@tool
@mlflow.trace(name="execute_sql", span_type=SpanType.TOOL)
def execute_sql(sql_query: str) -> dict[str, Any]:
    """Execute SQL query on Delta tables and return results.

    Use this tool to query data from Delta tables — filter, aggregate, join, or explore.
    Results are limited to 100 rows for display purposes (total row_count is included).

    IMPORTANT:
    - Only tables from the request context (allowed_uc_tables) can be queried.
    - Use full UC table names: catalog.schema.table (e.g., "ae_eco_datacatalog.dev.sales").
    - Invalid table references or unauthorized tables will return an error.

    Args:
        sql_query: SQL query to execute. Must reference allowed tables.
            CORRECT examples:
            - "SELECT * FROM catalog.schema.table LIMIT 10"
            - "SELECT product, SUM(amount) FROM catalog.schema.sales GROUP BY product"
            - "SELECT a.*, b.name FROM catalog.schema.table_a a JOIN catalog.schema.table_b b ON a.id = b.id"

            INCORRECT (will fail):
            - "SELECT * FROM unauthorized_table"  -- Table not in allowed_uc_tables
            - "SELECT * FROM table"  -- Missing catalog.schema prefix

    Returns:
        dict with:
        - rows: list of dicts (max 100 rows for display)
        - columns: list of column names
        - row_count: total number of rows (before truncation)
        - error: None if success, error message if failed
    """
    return execute_sql_impl(sql_query)


@tool
@mlflow.trace(name="sql_to_dataframe", span_type=SpanType.TOOL)
def sql_to_dataframe(sql_query: str, df_name: str) -> dict[str, Any]:
    """Execute SQL and register result as a pandas DataFrame for subsequent analysis.

    Use this tool BEFORE execute_code when you need to:
    - Perform pandas operations (filter, transform, calculate)
    - Create visualizations with matplotlib/seaborn
    - Do statistical analysis

    The DataFrame is registered as `{df_name}_df` and available in execute_code.

    IMPORTANT:
    - Only tables from allowed_uc_tables can be queried.
    - Results are limited to max_dataframe_rows (default 10,000).
    - The df_name suffix "_df" is automatically added (e.g., "sales" → "sales_df").

    Args:
        sql_query: SQL query to execute against allowed UC tables.
            CORRECT: "SELECT * FROM catalog.schema.table WHERE date > '2024-01-01'"
            INCORRECT: "SELECT * FROM unauthorized_table"

        df_name: Short descriptive name for the DataFrame (without "_df" suffix).
            CORRECT: "sales", "customers", "orders"
            INCORRECT: "sales_df" (will become "sales_df_df"), "my data" (use underscores)

    Returns:
        dict with:
        - df_name: The registered variable name (e.g., "sales_df")
        - shape: [rows, columns]
        - columns: list of column names
        - dtypes: dict of column types
        - preview: dict with first 10 rows as records
        - max_rows: row limit applied
        - error: None if success, error message if failed
    """
    return sql_to_dataframe_impl(sql_query, df_name)


@tool
@mlflow.trace(name="get_table_schema", span_type=SpanType.TOOL)
def get_table_schema(table_name: str) -> dict[str, Any]:
    """Get schema metadata and sample rows for a Delta table.

    Use this tool FIRST before querying to understand:
    - Available columns and their data types
    - Sample data values
    - Total row count

    This helps you write correct SQL queries and choose appropriate analysis methods.

    Args:
        table_name: Full Unity Catalog table name in catalog.schema.table format.
            CORRECT: "ae_eco_datacatalog_dev.cloud_databrick.sales_data"
            INCORRECT: "sales_data" (missing catalog.schema), "catalog.schema" (missing table)

    Returns:
        dict with:
        - table_name: The queried table name
        - schema: list of dicts with col_name, data_type, comment
        - sample_rows: first 5 rows as dicts
        - row_count: total number of rows in table
        - error: None if success, error message if failed
    """
    return get_table_schema_impl(table_name)


@tool
@mlflow.trace(name="execute_code", span_type=SpanType.TOOL)
def execute_code(code: str, image_name: str | None = None) -> dict[str, Any]:
    """Execute Python code for pandas analysis and matplotlib/seaborn visualizations.

    Available variables:
    - DataFrames registered via sql_to_dataframe (e.g., "sales_df", "customers_df")
    - Libraries: pd (pandas), np (numpy), plt (matplotlib.pyplot), sns (seaborn), matplotlib, Image

    CRITICAL - RESULT CAPTURE:
    The LAST EXPRESSION in your code is captured as the result, NOT assignments.
    To return a DataFrame or value, write it as the final line WITHOUT assignment.

    CORRECT code patterns:
    ```python
    # Return DataFrame directly (last expression)
    sales_df.head(10)

    # Return calculation result
    sales_df['revenue'].sum()

    # Create visualization
    plt.figure(figsize=(10, 6))
    plt.bar(sales_df['category'], sales_df['value'])
    plt.title('Sales by Category')
    plt.show()
    ```

    INCORRECT code patterns (result will be None):
    ```python
    # WRONG: Assignment doesn't return value
    result = sales_df.head(10)

    # WRONG: Assignment captures nothing
    df = sales_df.copy()
    df  # This works, but "result = df" doesn't
    ```

    SECURITY RESTRICTIONS:
    - Forbidden imports: os, sys, subprocess, socket, shutil, pathlib
    - Allowed imports: pandas, numpy, matplotlib, seaborn, json, math, re
    - Limited builtins: No open(), eval(), exec(), __import__() for forbidden modules

    IMAGE SAVING:
    When visualizations are produced, they are automatically saved to a Unity Catalog volume.
    The image path follows the pattern:
    /Volumes/{catalog}/{schema}/{image_volume}/{user_id}/{session_id}/{image_name}.png

    Use image_name to give the saved file a descriptive name (without .png extension).
    If image_name is not provided, images are saved as "visualization_1.png", "visualization_2.png", etc.
    The volume path for each saved image is returned in the "image_paths" field.

    Args:
        code: Python code to execute. Write result as LAST EXPRESSION (not assignment).

            For DataFrame results:
            - "sales_df.head(10)"
            - "sales_df.groupby('category').sum()"
            - "sales_df[sales_df['value'] > 100]"

            For scalar results:
            - "sales_df['revenue'].sum()"
            - "len(sales_df)"
            - "sales_df['price'].mean()"

            For visualizations:
            - "plt.figure()\nplt.plot(sales_df['x'], sales_df['y'])\nplt.show()"
            - "sns.barplot(data=sales_df, x='cat', y='val')\nplt.show()"

        image_name: Optional descriptive name for the generated visualization image (without .png extension).
            Used as the filename when saving to the UC volume. If multiple plots are generated,
            the first uses this name and subsequent ones append _2, _3, etc.
            If not provided, images are saved as "visualization_1.png", "visualization_2.png", etc.
            CORRECT: "sales_by_category", "revenue_trend", "top_customers"
            INCORRECT: "sales.png" (don't include extension), "/path/to/image" (don't include path)

    Returns:
        dict with:
        - success: True if code executed without errors
        - stdout: captured print output
        - stderr: captured error output
        - result: repr of last expression (for scalars, strings)
        - dataframe: dict with columns, records, shape, dtypes (for DataFrame results)
        - images: list of dicts with base64 data, data_url, title (for plots)
        - image_paths: list of UC volume paths where images were saved (for plots)
        - available_dataframes: list of registered DataFrame names
        - error: None if success, error message if failed
    """
    return execute_code_impl(code, image_name=image_name)


ALL_TOOLS = [
    execute_sql,
    get_table_schema,
    sql_to_dataframe,
    execute_code,
]
