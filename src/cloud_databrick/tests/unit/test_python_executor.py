"""Tests for CodeEnv sandbox - no Spark needed."""

import pytest
import pandas as pd
from cloud_databrick.agent.tools.python_executor import CodeEnv


@pytest.mark.unit
class TestCodeEnvForbiddenImports:
    def test_blocks_os_import(self):
        env = CodeEnv()
        result = env.execute("import os", {})
        assert result["success"] is False
        assert "forbidden module: os" in result["error"]

    def test_blocks_subprocess_from_import(self):
        env = CodeEnv()
        result = env.execute("from subprocess import run", {})
        assert result["success"] is False
        assert "forbidden module: subprocess" in result["error"]

    def test_allows_pandas_import(self):
        env = CodeEnv()
        result = env.execute("import pandas as pd; result = pd.DataFrame()", {})
        assert result["success"] is True

    def test_custom_forbid_list(self):
        env = CodeEnv(forbid_imports=["json"])
        result = env.execute("import json", {})
        assert result["success"] is False
        assert "forbidden module: json" in result["error"]


@pytest.mark.unit
class TestCodeEnvExecution:
    def test_dataframe_result_returned(self):
        env = CodeEnv()
        df = pd.DataFrame({"a": [1, 2, 3]})
        # Last expression (not assignment) is captured as __result__
        result = env.execute("sales_df.head(2)", {"sales_df": df})
        assert result["success"] is True
        assert result["dataframe"] is not None
        assert result["dataframe"]["shape"] == [2, 1]

    def test_last_expression_auto_assigned(self):
        env = CodeEnv()
        df = pd.DataFrame({"x": [10, 20]})
        code = "df = sales_df.copy()\ndf['y'] = df['x'] * 2\ndf"
        result = env.execute(code, {"sales_df": df})
        assert result["dataframe"]["columns"] == ["x", "y"]

    def test_matplotlib_figure_captured(self):
        env = CodeEnv()
        df = pd.DataFrame({"a": [1, 2], "b": [3, 4]})
        code = "plt.figure()\nplt.bar(sales_df['a'], sales_df['b'])\nplt.show()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert len(result["images"]) == 1
        assert result["images"][0]["type"] == "image"
        assert "data_url" in result["images"][0]

    def test_stdout_captured(self):
        env = CodeEnv()
        result = env.execute("print('hello world')", {})
        assert result["stdout"] == "hello world\n"

    def test_syntax_error_returned(self):
        env = CodeEnv()
        result = env.execute("invalid syntax here <<<", {})
        assert result["success"] is False
        assert result["error"] is not None


@pytest.mark.unit
class TestCodeEnvBuiltins:
    def test_safe_builtins_available(self):
        env = CodeEnv()
        result = env.execute("sum([1, 2, 3])", {})
        assert result["success"] is True
        assert result["result"] == "6"

    def test_dangerous_builtins_blocked_by_default(self):
        env = CodeEnv()
        result = env.execute("open('/etc/passwd')", {})
        assert result["success"] is False

    def test_full_builtins_allowed_with_flag(self):
        env = CodeEnv(allow_full_builtins=True)
        result = env.execute("eval('1 + 1')", {})
        assert result["success"] is True


@pytest.mark.unit
class TestCodeEnvPandasExecution:
    def test_dataframe_groupby(self):
        env = CodeEnv()
        df = pd.DataFrame({"category": ["A", "B", "A", "B"], "value": [10, 20, 30, 40]})
        code = "sales_df.groupby('category')['value'].sum().reset_index()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert result["dataframe"] is not None

    def test_dataframe_filter(self):
        env = CodeEnv()
        df = pd.DataFrame({"name": ["Alice", "Bob", "Charlie"], "age": [25, 30, 35]})
        code = "sales_df[sales_df['age'] > 28]"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert result["dataframe"]["shape"][0] == 2

    def test_dataframe_merge(self):
        env = CodeEnv()
        df1 = pd.DataFrame({"id": [1, 2], "name": ["Alice", "Bob"]})
        df2 = pd.DataFrame({"id": [1, 2], "city": ["NYC", "LA"]})
        code = "pd.merge(df1_df, df2_df, on='id')"
        result = env.execute(code, {"df1_df": df1, "df2_df": df2})
        assert result["success"] is True
        assert result["dataframe"]["shape"] == [2, 3]

    def test_dataframe_pivot_table(self):
        env = CodeEnv()
        df = pd.DataFrame(
            {
                "product": ["A", "B", "A", "B"],
                "quarter": ["Q1", "Q1", "Q2", "Q2"],
                "sales": [100, 200, 150, 250],
            }
        )
        code = "sales_df.pivot_table(index='product', columns='quarter', values='sales', aggfunc='sum')"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert result["dataframe"] is not None

    def test_dataframe_sort_values(self):
        env = CodeEnv()
        df = pd.DataFrame({"name": ["Charlie", "Alice", "Bob"], "score": [85, 90, 78]})
        code = "sales_df.sort_values('score', ascending=False)"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert result["dataframe"]["records"][0]["name"] == "Alice"

    def test_dataframe_apply_lambda(self):
        env = CodeEnv()
        df = pd.DataFrame({"value": [1, 2, 3, 4]})
        code = "sales_df['value'].apply(lambda x: x * 2)"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True

    def test_dataframe_fillna(self):
        env = CodeEnv()
        df = pd.DataFrame({"a": [1, None, 3], "b": [4, 5, None]})
        code = "sales_df.fillna(0)"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert result["dataframe"]["records"][1]["a"] == 0

    def test_dataframe_drop_duplicates(self):
        env = CodeEnv()
        df = pd.DataFrame({"a": [1, 2, 2, 3], "b": ["x", "y", "y", "z"]})
        code = "sales_df.drop_duplicates()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert result["dataframe"]["shape"][0] == 3


@pytest.mark.unit
class TestCodeEnvNumpyExecution:
    def test_numpy_array_creation(self):
        env = CodeEnv()
        code = "np.array([1, 2, 3, 4, 5])"
        result = env.execute(code, {})
        assert result["success"] is True

    def test_numpy_reshape(self):
        env = CodeEnv()
        code = "np.arange(12).reshape(3, 4)"
        result = env.execute(code, {})
        assert result["success"] is True

    def test_numpy_math_operations(self):
        env = CodeEnv()
        code = "np.mean([1, 2, 3, 4, 5])"
        result = env.execute(code, {})
        assert result["success"] is True
        assert "3.0" in result["result"]

    def test_numpy_random(self):
        env = CodeEnv()
        code = "np.random.rand(3, 3)"
        result = env.execute(code, {})
        assert result["success"] is True
        assert result["result"] is not None

    def test_numpy_dot_product(self):
        env = CodeEnv()
        code = "np.dot([1, 2, 3], [4, 5, 6])"
        result = env.execute(code, {})
        assert result["success"] is True
        # numpy returns np.int64, repr includes type
        assert "32" in result["result"]

    def test_numpy_filter(self):
        env = CodeEnv()
        code = "arr = np.array([1, 2, 3, 4, 5]); arr[arr > 2]"
        result = env.execute(code, {})
        assert result["success"] is True


@pytest.mark.unit
class TestCodeEnvMatplotlibFigure:
    def test_line_plot(self):
        env = CodeEnv()
        df = pd.DataFrame({"x": [1, 2, 3, 4], "y": [1, 4, 9, 16]})
        code = "plt.figure()\nplt.plot(sales_df['x'], sales_df['y'])\nplt.xlabel('X')\nplt.ylabel('Y')\nplt.title('Line Plot')\nplt.show()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert len(result["images"]) == 1
        assert result["images"][0]["title"] == "Line Plot"

    def test_scatter_plot(self):
        env = CodeEnv()
        df = pd.DataFrame({"x": [1, 2, 3], "y": [2, 4, 6]})
        code = "plt.figure()\nplt.scatter(sales_df['x'], sales_df['y'])\nplt.show()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert len(result["images"]) == 1

    def test_histogram(self):
        env = CodeEnv()
        df = pd.DataFrame({"values": [1, 2, 2, 3, 3, 3, 4, 4, 5]})
        code = "plt.figure()\nplt.hist(sales_df['values'], bins=5)\nplt.show()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert len(result["images"]) == 1

    def test_box_plot(self):
        env = CodeEnv()
        df = pd.DataFrame({"data": [1, 2, 3, 4, 5, 10, 20]})
        code = "plt.figure()\nplt.boxplot(sales_df['data'])\nplt.show()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True

    def test_subplots(self):
        env = CodeEnv()
        code = "fig, axes = plt.subplots(2, 1)\naxes[0].plot([1,2,3])\naxes[1].plot([3,2,1])\nplt.show()"
        result = env.execute(code, {})
        assert result["success"] is True

    def test_multiple_figures(self):
        env = CodeEnv()
        code = (
            "plt.figure()\nplt.plot([1,2])\nplt.figure()\nplt.plot([3,4])\nplt.show()"
        )
        result = env.execute(code, {})
        assert result["success"] is True
        assert len(result["images"]) == 2


@pytest.mark.unit
class TestCodeEnvSeabornPlot:
    def test_seaborn_barplot(self):
        env = CodeEnv()
        df = pd.DataFrame({"category": ["A", "B", "C"], "value": [10, 20, 15]})
        code = "plt.figure()\nsns.barplot(data=sales_df, x='category', y='value')\nplt.title('Bar Plot')\nplt.show()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert len(result["images"]) >= 1
        assert result["images"][0]["title"] == "Bar Plot"

    def test_seaborn_histplot(self):
        env = CodeEnv()
        df = pd.DataFrame({"values": [1, 2, 2, 3, 3, 3, 4, 5]})
        code = "plt.figure()\nsns.histplot(data=sales_df, x='values', kde=True)\nplt.show()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True

    def test_seaborn_boxplot(self):
        env = CodeEnv()
        df = pd.DataFrame({"category": ["A", "A", "B", "B"], "value": [1, 2, 3, 4]})
        code = "plt.figure()\nsns.boxplot(data=sales_df, x='category', y='value')\nplt.show()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True

    def test_seaborn_heatmap(self):
        env = CodeEnv()
        df = pd.DataFrame(
            {"A": [1, 2, 3], "B": [4, 5, 6], "C": [7, 8, 9]}, index=[1, 2, 3]
        )
        code = "plt.figure()\nsns.heatmap(sales_df, annot=True)\nplt.show()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True


@pytest.mark.unit
class TestCodeEnvDataManipulation:
    def test_chained_operations(self):
        env = CodeEnv()
        df = pd.DataFrame({"a": [1, 2, 3, 4, 5], "b": [5, 4, 3, 2, 1]})
        code = "sales_df.sort_values('a').head(3)"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert result["dataframe"]["shape"][0] == 3

    def test_multiple_dataframes(self):
        env = CodeEnv()
        df1 = pd.DataFrame({"x": [1, 2, 3]})
        df2 = pd.DataFrame({"y": [4, 5, 6]})
        code = "pd.concat([df1_df, df2_df], axis=1)"
        result = env.execute(code, {"df1_df": df1, "df2_df": df2})
        assert result["success"] is True
        assert result["dataframe"]["shape"] == [3, 2]  # shape is list, not tuple

    def test_complex_calculation(self):
        env = CodeEnv()
        df = pd.DataFrame({"price": [100, 200, 150], "quantity": [2, 1, 3]})
        code = "(sales_df['price'] * sales_df['quantity']).sum()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert "850" in result["result"]  # numpy returns np.int64(850)

    def test_string_operations(self):
        env = CodeEnv()
        df = pd.DataFrame({"name": ["alice", "bob", "charlie"]})
        code = "pd.DataFrame({'name': sales_df['name'].str.upper()})"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert result["dataframe"]["records"][0]["name"] == "ALICE"


@pytest.mark.unit
class TestCodeEnvEdgeCases:
    def test_empty_dataframe(self):
        env = CodeEnv()
        df = pd.DataFrame({"col": []})
        code = "sales_df.head()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True

    # def test_large_dataframe(self):
    #     env = CodeEnv()
    #     df = pd.DataFrame({"a": range(1000)})
    #     code = "sales_df.describe()"
    #     result = env.execute(code, {"sales_df": df})
    #     assert result["success"] is True

    def test_mixed_dtypes(self):
        env = CodeEnv()
        df = pd.DataFrame(
            {"int_col": [1, 2], "float_col": [1.5, 2.5], "str_col": ["a", "b"]}
        )
        code = "sales_df.dtypes"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True

    def test_none_value_handling(self):
        env = CodeEnv()
        df = pd.DataFrame({"a": [1, None, 3]})
        code = "sales_df.isnull().sum().sum()"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
        assert "1" in result["result"]  # numpy returns np.int64(1)

    def test_datetime_operations(self):
        env = CodeEnv()
        df = pd.DataFrame({"date": pd.date_range("2024-01-01", periods=3)})
        code = "sales_df['date'].dt.year"
        result = env.execute(code, {"sales_df": df})
        assert result["success"] is True
