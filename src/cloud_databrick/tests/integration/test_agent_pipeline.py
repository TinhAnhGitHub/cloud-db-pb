"""Integration tests for full agent pipeline: SQL → DataFrame → Code execution."""

import pytest
import pandas as pd
from cloud_databrick.agent.tools.sql_executor import (
    execute_sql_impl,
    sql_to_dataframe_impl,
    get_table_schema_impl,
)
from cloud_databrick.agent.tools.python_executor import execute_code_impl
from cloud_databrick.agent.config.models import (
    RuntimeRequestConfig,
    SelectedTableConfig,
)
from cloud_databrick.agent.runtime.context import (
    set_runtime_request_context,
    reset_runtime_request_context,
)


@pytest.mark.integration
class TestFullAgentPipeline:
    """End-to-end pipeline tests combining all tools."""

    def test_sql_to_dataframe_to_analysis(self, test_table, runtime_context):
        """Full pipeline: SQL query → DataFrame → analysis."""
        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")

        code = """
summary = data_df.describe()
{
    'mean_value': float(summary['value']['mean']),
    'max_value': float(summary['value']['max']),
    'min_value': float(summary['value']['min']),
}
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_sql_to_dataframe_to_visualization(self, test_table, runtime_context):
        """Full pipeline: SQL query → DataFrame → visualization."""
        sql_to_dataframe_impl(f"SELECT name, value FROM {test_table}", "viz")

        code = """
plt.figure(figsize=(10, 6))
plt.bar(viz_df['name'], viz_df['value'], color='steelblue')
plt.xlabel('Name')
plt.ylabel('Value')
plt.title('Values by Name')
plt.xticks(rotation=45)
plt.tight_layout()
plt.show()
"""
        result = execute_code_impl(code)
        assert result["success"] is True
        assert len(result["images"]) >= 1

    def test_multiple_sql_queries_then_merge(self, test_table, runtime_context):
        """Multiple SQL queries, then merge in pandas."""
        sql_to_dataframe_impl(f"SELECT id, name FROM {test_table}", "names")
        sql_to_dataframe_impl(f"SELECT id, value FROM {test_table}", "values")

        code = """
merged = pd.merge(names_df, values_df, on='id')
merged['value_squared'] = merged['value'] ** 2
merged
"""
        result = execute_code_impl(code)
        assert result["success"] is True
        assert result["dataframe"] is not None
        assert result["dataframe"]["shape"][0] == 5

    def test_sql_aggregation_then_pandas_analysis(self, test_table, runtime_context):
        """SQL aggregation followed by pandas analysis."""
        sql_to_dataframe_impl(
            f"SELECT name, SUM(value) as total FROM {test_table} GROUP BY name", "agg"
        )

        code = """
agg_df = agg_df.sort_values('total', ascending=False)
top_name = agg_df.iloc[0]['name']
total_sum = agg_df['total'].sum()
{'top_name': top_name, 'total_sum': total_sum}
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_sql_filter_then_pandas_operations(self, test_table, runtime_context):
        """SQL filter followed by pandas operations."""
        sql_to_dataframe_impl(
            f"SELECT * FROM {test_table} WHERE value > 150", "filtered"
        )

        code = """
filtered_df['category'] = filtered_df['value'].apply(
    lambda x: 'high' if x > 250 else 'medium'
)
filtered_df.groupby('category')['value'].agg(['mean', 'count']).to_dict()
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_sql_join_then_seaborn_plot(self, db_cursor, test_schema, runtime_context):
        """SQL join followed by seaborn visualization."""
        connection, cursor = db_cursor
        table1 = f"ae_eco_datacatalog_dev.{test_schema}.pipeline_t1"
        table2 = f"ae_eco_datacatalog_dev.{test_schema}.pipeline_t2"

        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table1}")
        cursor.execute(f"DROP TABLE IF EXISTS {table2}")
        cursor.execute(f"CREATE TABLE {table1} (id INT, name STRING)")
        cursor.execute(f"CREATE TABLE {table2} (id INT, value INT)")
        cursor.execute(
            f"INSERT INTO {table1} VALUES (1, 'Alice'), (2, 'Bob'), (3, 'Charlie')"
        )
        cursor.execute(f"INSERT INTO {table2} VALUES (1, 100), (2, 200), (3, 150)")

        config = RuntimeRequestConfig(
            selected_tables=[
                SelectedTableConfig(uc_table=table1),
                SelectedTableConfig(uc_table=table2),
            ]
        )
        token = set_runtime_request_context(config)

        sql_to_dataframe_impl(
            f"SELECT t1.name, t2.value FROM {table1} t1 JOIN {table2} t2 ON t1.id = t2.id",
            "joined",
        )

        code = """
plt.figure()
sns.barplot(data=joined_df, x='name', y='value')
plt.title('Joined Data Bar Plot')
plt.show()
"""
        result = execute_code_impl(code)
        assert result["success"] is True
        assert len(result["images"]) >= 1

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table1}")
        cursor.execute(f"DROP TABLE IF EXISTS {table2}")

    def test_sql_schema_then_data_analysis(self, test_table, runtime_context):
        """Get schema first, then analyze data."""
        schema_result = get_table_schema_impl(test_table)
        assert schema_result["error"] is None
        assert schema_result["row_count"] == 5

        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")

        code = """
{
    'columns': list(data_df.columns),
    'shape': list(data_df.shape),
    'dtypes': {col: str(dtype) for col, dtype in data_df.dtypes.items()}
}
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_chained_sql_and_code_with_error_handling(
        self, test_table, runtime_context
    ):
        """Pipeline with error handling at each step."""
        sql_result = execute_sql_impl(f"SELECT * FROM {test_table}")
        assert sql_result["error"] is None

        df_result = sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")
        assert df_result["error"] is None

        code_result = execute_code_impl("data_df['value'].sum()")
        assert code_result["success"] is True
        assert "1000" in code_result["result"]

    def test_pipeline_with_multiple_visualizations(self, test_table, runtime_context):
        """Pipeline generating multiple visualizations."""
        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")

        code = """
fig, axes = plt.subplots(2, 2, figsize=(12, 8))

axes[0, 0].bar(data_df['name'], data_df['value'])
axes[0, 0].set_title('Bar Chart')

axes[0, 1].pie(data_df['value'], labels=data_df['name'], autopct='%1.1f%%')
axes[0, 1].set_title('Pie Chart')

axes[1, 0].plot(data_df['id'], data_df['value'], marker='o')
axes[1, 0].set_title('Line Chart')

axes[1, 1].boxplot(data_df['value'])
axes[1, 1].set_title('Box Plot')

plt.tight_layout()
plt.show()
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_pipeline_with_statistical_analysis(
        self, db_cursor, test_schema, runtime_context
    ):
        """Pipeline with statistical analysis."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.stats_test"
        import numpy as np

        np.random.seed(42)

        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(
            f"CREATE TABLE {table_name} (id INT, `group` STRING, value DOUBLE)"
        )
        data = [
            (i, np.random.choice(["A", "B", "C"]), float(np.random.normal(100, 20)))
            for i in range(100)
        ]
        for row in data:
            cursor.execute(
                f"INSERT INTO {table_name} VALUES ({row[0]}, '{row[1]}', {row[2]})"
            )

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        sql_to_dataframe_impl(f"SELECT * FROM {table_name}", "stats")

        code = """
group_stats = stats_df.groupby('group')['value'].agg(['mean', 'std', 'count'])
{
    'overall_mean': float(stats_df['value'].mean()),
    'overall_std': float(stats_df['value'].std()),
    'group_means': group_stats['mean'].to_dict(),
    'group_counts': group_stats['count'].to_dict(),
}
"""
        result = execute_code_impl(code)
        assert result["success"] is True

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_pipeline_with_time_series_analysis(
        self, db_cursor, test_schema, runtime_context
    ):
        """Pipeline with time series analysis."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.time_series_pipeline"

        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (date DATE, value INT)")

        dates = pd.date_range("2024-01-01", periods=30, freq="D")
        for i, d in enumerate(dates):
            cursor.execute(
                f"INSERT INTO {table_name} VALUES ('{d.strftime('%Y-%m-%d')}', {i})"
            )

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        sql_to_dataframe_impl(f"SELECT * FROM {table_name}", "ts")

        code = """
ts_df['date'] = pd.to_datetime(ts_df['date'])
ts_df = ts_df.set_index('date')
ts_df['rolling_mean'] = ts_df['value'].rolling(window=7).mean()
ts_df['daily_change'] = ts_df['value'].diff()
{
    'last_rolling_mean': float(ts_df['rolling_mean'].dropna().iloc[-1]),
    'total_change': float(ts_df['value'].iloc[-1] - ts_df['value'].iloc[0]),
}
"""
        result = execute_code_impl(code)
        assert result["success"] is True

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_pipeline_with_dataframe_chain(self, test_table, runtime_context):
        """Chain of DataFrame operations."""
        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")

        code = """
step1 = data_df[data_df['value'] > 100]
step2 = step1.sort_values('value', ascending=False)
step3 = step2.head(3)
step3
"""
        result = execute_code_impl(code)
        assert result["success"] is True
        assert result["dataframe"] is not None
        assert result["dataframe"]["shape"][0] == 3

    def test_pipeline_with_custom_functions(self, test_table, runtime_context):
        """Pipeline with custom analysis functions."""
        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")

        code = """
def categorize_value(val):
    if val >= 250:
        return 'high'
    elif val >= 150:
        return 'medium'
    else:
        return 'low'

data_df['category'] = data_df['value'].apply(categorize_value)
data_df.groupby('category').agg(
    count=('value', 'count'),
    avg_value=('value', 'mean'),
    total_value=('value', 'sum')
).to_dict()
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_pipeline_with_error_recovery(self, test_table, runtime_context):
        """Pipeline that handles errors gracefully."""
        sql_result = execute_sql_impl(f"SELECT * FROM {test_table}")
        assert sql_result["error"] is None

        df_result = sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")
        assert df_result["error"] is None

        code_with_error = "data_df['nonexistent_column']"
        error_result = execute_code_impl(code_with_error)
        assert error_result["success"] is False

        code_fixed = "data_df['value'].sum()"
        fixed_result = execute_code_impl(code_fixed)
        assert fixed_result["success"] is True


#     def test_pipeline_with_large_dataset(self, db_cursor, test_schema, runtime_context):
#         """Pipeline with larger dataset."""
#         connection, cursor = db_cursor
#         table_name = f"ae_eco_datacatalog_dev.{test_schema}.large_pipeline"

#         cursor.execute(f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}")
#         cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
#         cursor.execute(f"CREATE TABLE {table_name} (id INT)")
#         for i in range(1000):
#             cursor.execute(f"INSERT INTO {table_name} VALUES ({i})")

#         config = RuntimeRequestConfig(selected_tables=[SelectedTableConfig(uc_table=table_name)])
#         token = set_runtime_request_context(config)

#         sql_to_dataframe_impl(f"SELECT * FROM {table_name}", "large")

#         code = """
# result = {
#     'count': len(large_df),
#     'mean_id': float(large_df['id'].mean()),
#     'max_id': int(large_df['id'].max()),
#     'min_id': int(large_df['id'].min()),
# }
# """
#         result = execute_code_impl(code)
#         assert result["success"] is True
#         assert result["result"]["count"] == 1000

#         reset_runtime_request_context(token)
#         cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
