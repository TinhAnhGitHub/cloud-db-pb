"""Resuable mock fixtures for agent unit tests"""

import pandas as pd


class MockRow:
    """Mock pyspark.sql.Row supporting .asDict() and attribute access."""

    def __init__(self, row_dict: dict):
        self._dict = row_dict

    def asDict(self) -> dict:
        return self._dict

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        return self._dict.get(name)

    def __repr__(self):
        return f"MockRow({self._dict})"


class FakeSparkDF:
    """Mock Spark DataFrame with toPandas(), collect(), limit()."""

    def __init__(self, pandas_df: pd.DataFrame):
        self._df = pandas_df
        self.columns = list(pandas_df.columns)

    def toPandas(self) -> pd.DataFrame:
        return self._df

    def limit(self, n: int) -> "FakeSparkDF":
        return FakeSparkDF(self._df.head(n))

    def collect(self) -> list[MockRow]:
        return [MockRow(row) for row in self._df.to_dict(orient="records")]


class FakeSparkSession:
    """Mock sql.SparkSession.builder.getOrCreate()."""

    def __init__(self, result_df: pd.DataFrame):
        self._result_df = result_df
        self._executed_queries: list[str] = []

    def sql(self, query: str) -> FakeSparkDF:
        self._executed_queries.append(query)
        return FakeSparkDF(self._result_df)

    @property
    def executed_queries(self) -> list[str]:
        return self._executed_queries


def mock_spark_session(monkeypatch, result_df: pd.DataFrame) -> FakeSparkSession:
    from pyspark.sql import SparkSession

    fake_session = FakeSparkSession(result_df)

    class FakeBuilder:
        def getOrCreate(self):
            return fake_session

    monkeypatch.setattr(SparkSession, "builder", FakeBuilder())
    return fake_session
