"""Integration tests for execute_code with real pandas/matplotlib."""

import pytest
from cloud_databrick.agent.tools.python_executor import execute_code_impl
from cloud_databrick.agent.tools.sql_executor import sql_to_dataframe_impl
from cloud_databrick.agent.runtime.context import (
    set_dataframe_registry,
    set_runtime_request_context,
    reset_runtime_request_context,
)


@pytest.mark.integration
class TestExecuteCodeIntegration:
    def test_chained_pipeline_sql_to_code(self, test_table, runtime_context):
        sql_result = sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")
        assert sql_result["error"] is None

        code = "summary = data_df.describe()\nsummary"
        result = execute_code_impl(code)
        assert result["success"] is True
        assert result["dataframe"] is not None
        # describe() returns statistics rows (count, mean, std, etc.) indexed by stats
        # columns are the original numeric columns (id, value)
        assert "id" in result["dataframe"]["columns"]
        assert "value" in result["dataframe"]["columns"]

    def test_visualization_generates_image(self, test_table, runtime_context):
        sql_to_dataframe_impl(f"SELECT id, value FROM {test_table}", "chart")
        code = """
plt.figure(figsize=(8, 4))
plt.bar(chart_df['id'], chart_df['value'])
plt.title('Values by ID')
plt.xlabel('ID')
plt.ylabel('Value')
plt.show()
"""
        result = execute_code_impl(code)
        assert result["success"] is True
        assert len(result["images"]) >= 1
        assert result["images"][0]["title"] == "Values by ID"

    def test_no_dataframes_registered_error(self):
        """Error when no DataFrames available."""
        from cloud_databrick.agent.runtime.context import reset_dataframe_registry

        token = set_dataframe_registry()
        reset_dataframe_registry(token)

        result = execute_code_impl("some_df.head()")
        assert result["success"] is False
        assert "No DataFrames are available" in result["error"]

    def test_multiple_dataframes_access(self, test_table, runtime_context):
        """Access multiple registered DataFrames."""
        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "df1")
        sql_to_dataframe_impl(f"SELECT id, value FROM {test_table}", "df2")

        code = "pd.merge(df1_df, df2_df, on='id')"
        result = execute_code_impl(code)
        assert result["success"] is True
        assert result["dataframe"] is not None

    def test_chained_multiple_operations(self, test_table, runtime_context):
        """Multiple chained pandas operations."""
        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")

        code = """
filtered = data_df[data_df['value'] > 100]
grouped = filtered.groupby('name')['value'].sum().reset_index()
grouped
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_seaborn_plot_generation(self, test_table, runtime_context):
        """Seaborn visualizations work."""
        sql_to_dataframe_impl(f"SELECT name, value FROM {test_table}", "viz")

        code = """
plt.figure(figsize=(10, 6))
sns.barplot(data=viz_df, x='name', y='value', palette='viridis')
plt.title('Seaborn Bar Plot')
plt.xticks(rotation=45)
plt.tight_layout()
plt.show()
"""
        result = execute_code_impl(code)
        assert result["success"] is True
        assert len(result["images"]) >= 1

    def test_matplotlib_subplots(self, test_table, runtime_context):
        """Multiple subplots work."""
        sql_to_dataframe_impl(f"SELECT id, value FROM {test_table}", "data")

        code = """
fig, (ax1, ax2) = plt.subplots(2, 1)
ax1.bar(data_df['id'], data_df['value'])
ax1.set_title('Bar Chart')
ax2.plot(data_df['id'], data_df['value'])
ax2.set_title('Line Chart')
plt.tight_layout()
plt.show()
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_error_in_user_code_returns_error(self, test_table, runtime_context):
        """Runtime errors in user code are caught."""
        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")

        code = "data_df['nonexistent_column']"
        result = execute_code_impl(code)
        assert result["success"] is False
        assert result["error"] is not None

    def test_pandas_profiling_style_output(self, test_table, runtime_context):
        """Pandas describe + info style operations."""
        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")

        code = """
stats = data_df.describe()
corr = data_df[['id', 'value']].corr()
stats
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_available_dataframes_in_response(self, test_table, runtime_context):
        """Check available_dataframes is populated."""
        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "test")

        result = execute_code_impl("1 + 1")
        assert result["success"] is True
        assert "test_df" in result["available_dataframes"]

    def test_code_with_for_loop(self, test_table, runtime_context):
        """For loops work in code execution."""
        sql_to_dataframe_impl(f"SELECT value FROM {test_table}", "data")

        code = """
total = 0
for val in data_df['value']:
    total += val
total
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_code_with_list_comprehension(self, test_table, runtime_context):
        """List comprehensions work."""
        sql_to_dataframe_impl(f"SELECT value FROM {test_table}", "data")

        code = "[x * 2 for x in data_df['value']]"
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_matplotlib_without_show(self, test_table, runtime_context):
        """plt.savefig() without plt.show() also captures figure."""
        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")

        code = """
import io
plt.figure()
plt.plot([1, 2, 3])
buf = io.BytesIO()
plt.savefig(buf, format='png')
buf.seek(0)
'saved'
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_multiple_figures_captured(self, test_table, runtime_context):
        """Multiple figures should all be captured."""
        sql_to_dataframe_impl(f"SELECT * FROM {test_table}", "data")

        code = """
plt.figure()
plt.plot([1, 2, 3])
plt.title('Figure 1')
plt.figure()
plt.bar(['A', 'B', 'C'], [1, 2, 3])
plt.title('Figure 2')
plt.show()
"""
        result = execute_code_impl(code)
        assert result["success"] is True
        assert len(result["images"]) == 2

    def test_seaborn_heatmap(self, test_table, runtime_context):
        """Seaborn heatmap should work."""
        sql_to_dataframe_impl(f"SELECT id, value FROM {test_table}", "data")

        code = """
import numpy as np
corr_matrix = data_df.corr()
plt.figure(figsize=(8, 6))
sns.heatmap(corr_matrix, annot=True, cmap='coolwarm')
plt.title('Correlation Heatmap')
plt.show()
"""
        result = execute_code_impl(code)
        assert result["success"] is True
        assert len(result["images"]) >= 1

    def test_code_with_function_definition(self, test_table, runtime_context):
        """Code with function definitions should work."""
        sql_to_dataframe_impl(f"SELECT value FROM {test_table}", "data")

        code = """
def calculate_stats(df):
    return {
        'mean': df.mean(),
        'std': df.std(),
        'min': df.min(),
        'max': df.max()
    }

calculate_stats(data_df['value'])
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_code_with_try_except(self, test_table, runtime_context):
        """Code with try/except should work."""
        sql_to_dataframe_impl(f"SELECT value FROM {test_table}", "data")

        code = """
try:
    data_df['value'].mean()
except Exception as e:
    f"Error: {e}"
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_code_with_lambda_functions(self, test_table, runtime_context):
        """Lambda functions should work."""
        sql_to_dataframe_impl(f"SELECT value FROM {test_table}", "data")

        code = """
doubled = data_df['value'].apply(lambda x: x * 2)
categorized = data_df['value'].apply(lambda x: 'high' if x > 200 else 'low')
{'doubled_sum': doubled.sum(), 'categories': categorized.value_counts().to_dict()}
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_code_with_context_manager(self, test_table, runtime_context):
        """Context managers should work."""
        sql_to_dataframe_impl(f"SELECT value FROM {test_table}", "data")

        code = """
from contextlib import contextmanager

@contextmanager
def timer():
    import time
    start = time.time()
    yield
    elapsed = time.time() - start

with timer():
    data_df['value'].sum()
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_code_with_import_inside(self, test_table, runtime_context):
        """Import inside code should be blocked for forbidden modules."""
        sql_to_dataframe_impl(f"SELECT value FROM {test_table}", "data")

        code = "import os; os.getcwd()"
        result = execute_code_impl(code)
        assert result["success"] is False
        assert "forbidden" in result["error"].lower()

    def test_code_with_numpy_operations(self, test_table, runtime_context):
        """NumPy operations should work."""
        sql_to_dataframe_impl(f"SELECT value FROM {test_table}", "data")

        code = """
values = data_df['value'].values
mean_val = np.mean(values)
std_val = np.std(values)
normalized = (values - mean_val) / std_val
{'mean': float(mean_val), 'std': float(std_val), 'normalized_sum': float(np.sum(normalized))}
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_code_with_pandas_time_series(
        self, db_cursor, test_schema, runtime_context
    ):
        """Pandas time series operations should work."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.time_series"
        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (date STRING, value INT)")
        cursor.execute(f"INSERT INTO {table_name} VALUES ('2024-01-01', 100)")
        cursor.execute(f"INSERT INTO {table_name} VALUES ('2024-01-02', 150)")
        cursor.execute(f"INSERT INTO {table_name} VALUES ('2024-01-03', 120)")

        from cloud_databrick.agent.config.models import (
            RuntimeRequestConfig,
            SelectedTableConfig,
        )

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        sql_to_dataframe_impl(f"SELECT * FROM {table_name}", "ts")

        code = """
ts_df['date'] = pd.to_datetime(ts_df['date'])
ts_df = ts_df.set_index('date')
rolling_mean = ts_df['value'].rolling(window=2).mean()
rolling_mean.dropna().to_dict()
"""
        result = execute_code_impl(code)
        assert result["success"] is True

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    def test_code_with_pandas_string_operations(self, test_table, runtime_context):
        """Pandas string operations should work."""
        sql_to_dataframe_impl(f"SELECT name FROM {test_table}", "data")

        code = """
{
    'upper': data_df['name'].str.upper().tolist(),
    'length': data_df['name'].str.len().tolist(),
    'contains_a': data_df['name'].str.contains('a', case=False).sum()
}
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_code_with_pandas_merge_operations(self, test_table, runtime_context):
        """Pandas merge/join operations should work."""
        sql_to_dataframe_impl(f"SELECT id, name FROM {test_table}", "names")
        sql_to_dataframe_impl(f"SELECT id, value FROM {test_table}", "values")

        code = """
merged = pd.merge(names_df, values_df, on='id', how='inner')
merged
"""
        result = execute_code_impl(code)
        assert result["success"] is True
        assert result["dataframe"] is not None
        assert result["dataframe"]["shape"][0] == 5

    def test_code_with_pandas_pivot(self, test_table, runtime_context):
        """Pandas pivot operations should work."""
        sql_to_dataframe_impl(f"SELECT name, value FROM {test_table}", "data")

        code = """
data_df['category'] = data_df['value'].apply(lambda x: 'high' if x > 200 else 'low')
pivoted = data_df.pivot_table(index='category', values='value', aggfunc=['mean', 'sum', 'count'])
pivoted.to_dict()
"""
        result = execute_code_impl(code)
        assert result["success"] is True

    def test_code_with_matplotlib_customization(self, test_table, runtime_context):
        """Matplotlib customization should work."""
        sql_to_dataframe_impl(f"SELECT name, value FROM {test_table}", "data")

        code = """
plt.style.use('seaborn-v0_8-darkgrid')
fig, ax = plt.subplots(figsize=(10, 6))
colors = plt.cm.viridis(np.linspace(0, 1, len(data_df)))
bars = ax.bar(data_df['name'], data_df['value'], color=colors)
for bar, val in zip(bars, data_df['value']):
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 5, str(val), ha='center')
ax.set_xlabel('Name', fontsize=12)
ax.set_ylabel('Value', fontsize=12)
ax.set_title('Custom Bar Chart', fontsize=14)
plt.tight_layout()
plt.show()
"""
        result = execute_code_impl(code)
        assert result["success"] is True
        assert len(result["images"]) >= 1

    def test_code_with_seaborn_pairplot(self, db_cursor, test_schema, runtime_context):
        """Seaborn pairplot should work."""
        connection, cursor = db_cursor
        table_name = f"ae_eco_datacatalog_dev.{test_schema}.pairplot_test"
        cursor.execute(
            f"CREATE SCHEMA IF NOT EXISTS ae_eco_datacatalog_dev.{test_schema}"
        )
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
        cursor.execute(f"CREATE TABLE {table_name} (id INT, x INT, y INT)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (1, 10, 20)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (2, 20, 40)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (3, 30, 60)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (4, 40, 80)")
        cursor.execute(f"INSERT INTO {table_name} VALUES (5, 50, 100)")

        from cloud_databrick.agent.config.models import (
            RuntimeRequestConfig,
            SelectedTableConfig,
        )

        config = RuntimeRequestConfig(
            selected_tables=[SelectedTableConfig(uc_table=table_name)]
        )
        token = set_runtime_request_context(config)

        sql_to_dataframe_impl(f"SELECT x, y FROM {table_name}", "data")

        code = """
plt.figure(figsize=(8, 6))
sns.regplot(data=data_df, x='x', y='y')
plt.title('Regression Plot')
plt.show()
"""
        result = execute_code_impl(code)
        assert result["success"] is True

        reset_runtime_request_context(token)
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
