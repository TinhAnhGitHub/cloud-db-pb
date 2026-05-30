"""
Global Config Schema for the whole project
"""

from typing import Literal
from pydantic import BaseModel, Field

from pyspark.sql.types import (
    StructType,
    StructField,
    StringType,
    IntegerType,
    ArrayType,
    MapType,
)


class UnityCatalogConfig(BaseModel):
    """Configuration for accessing the Unity Catalog.

    Attributes:
        catalog_name (str): The catalog name.
        schema_name (str): The schema name within the catalog.
    """

    catalog_name: str
    schema_name: str


class DeltaTableConfig(BaseModel):
    """Configuration for Delta tables storage in Unity Catalog.

    Separate from UnityCatalogConfig to allow different schema for cleaned data.
    """

    catalog_name: str
    schema_name: str


class DataAnalystUploadedCsvSchema(BaseModel):
    """This is the schema of the `data_analyst_uploaded_csv` table"""

    file_id: str = Field(..., description="Unique id of the file")
    user_id: str = Field(..., description="This is the user id")
    volume_path: str
    delta_table_path: str = Field(default="", description="UC path to the Delta table")
    row_count: int
    columns: list[str]
    status: Literal["uploaded", "processed", "failed"]
    uploaded_at: str
    processed_at: str
    metadata: dict

    def to_pyspark_schema(self) -> StructType:
        return StructType(
            [
                StructField("file_id", StringType(), False),
                StructField("user_id", StringType(), False),
                StructField("volume_path", StringType(), True),
                StructField("delta_table_path", StringType(), True),
                StructField("row_count", IntegerType(), True),
                StructField("columns", ArrayType(StringType()), True),
                StructField("status", StringType(), True),
                StructField("uploaded_at", StringType(), True),
                StructField("processed_at", StringType(), True),
                StructField("metadata", MapType(StringType(), StringType()), True),
            ]
        )
