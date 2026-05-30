"""
CSV Processor for the Data Analyst Agent.
Handles reading CSV from volume, cleaning, and writing to a single table.
"""

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as spark_func

from cloud_databrick.job.utility import save_as_delta_table, upsert_metadata_record
from cloud_databrick.shared.config import (
    UnityCatalogConfig,
    DataAnalystUploadedCsvSchema,
    DeltaTableConfig,
)
from cloud_databrick.shared.constants import get_delta_table_name


def read_csv_from_volume(
    volume_path: str, spark: SparkSession, file_id: str, user_id: str
) -> tuple[DataFrame, DataAnalystUploadedCsvSchema]:
    """Read CSV file from Unity Catalog Volume."""
    current_time = datetime.now(timezone.utc).isoformat()
    df = (
        spark.read.option("header", "true")
        .option("inferSchema", "true")
        .csv(volume_path)
    )

    file_metadata = {}

    new_record = DataAnalystUploadedCsvSchema(
        file_id=file_id,
        user_id=user_id,
        volume_path=volume_path,
        row_count=file_metadata.get("row_count", 0),
        columns=file_metadata.get("column_names", []),
        status="processed",
        uploaded_at=current_time,
        processed_at="",
        metadata=file_metadata,
    )
    return df, new_record


def extract_metadata(df: DataFrame, volume_path: str) -> dict:
    """Extract metadata from the DataFrame."""
    return {
        "row_count": df.count(),
        "column_count": len(df.columns),
        "column_names": df.columns,
        "dtypes": {col: str(dtype) for col, dtype in df.dtypes},
        "volume_path": volume_path,
    }


def clean_data(df: DataFrame) -> DataFrame:
    """Clean the DataFrame by:
    - Removing rows where all columns are null
    - Trimming whitespace from string columns
    - Removing duplicate rows
    - Replacing empty strings with null
    """
    df = df.dropna(how="all")

    string_columns = [col for col, dtype in df.dtypes if dtype == "string"]
    for col in string_columns:
        df = df.withColumn(col, spark_func.trim(spark_func.col(col)))

    df = df.dropDuplicates()

    for col in string_columns:
        df = df.withColumn(
            col,
            spark_func.when(spark_func.col(col) == "", None).otherwise(
                spark_func.col(col)
            ),
        )

    return df


def write_to_table_and_volume(
    df: DataFrame,
    schema: DataAnalystUploadedCsvSchema,
    metadata: dict,
    uc_config: UnityCatalogConfig,
    delta_config: DeltaTableConfig,
    table_name: str,
    spark: SparkSession,
) -> None:
    """Write cleaned DataFrame as Delta table and update metadata table.

    Uses upsert_metadata_record to UPDATE existing records (from backend SSE)
    or INSERT new records (legacy case).
    """
    current_time = datetime.now(timezone.utc).isoformat()

    delta_table_name = get_delta_table_name(schema.file_id)

    # Save cleaned data as Delta table
    delta_table_path = save_as_delta_table(
        df=df,
        delta_config=delta_config,
        table_name=delta_table_name,
        spark=spark,
    )

    # Update schema with processing results
    schema.metadata = metadata
    schema.row_count = metadata["row_count"]
    schema.columns = metadata["column_names"]
    schema.delta_table_path = delta_table_path
    schema.processed_at = current_time

    # Upsert metadata record (UPDATE if exists, INSERT if not)
    upsert_metadata_record(
        schema_dict=schema.model_dump(),
        uc_config=uc_config,
        table_name=table_name,
        spark=spark,
    )


def process_csv(
    volume_file_path: str,
    table_name: str,
    user_id: str,
    uc_config: UnityCatalogConfig,
    delta_config: DeltaTableConfig,
    spark: SparkSession,
    file_id: str | None = None,
) -> dict:
    """Process a CSV file from volume to Delta table.

    Reads CSV, cleans it, saves as Delta table, and records metadata.

    Args:
        volume_file_path: Path to CSV in volume
        table_name: Metadata table name
        user_id: User ID for tracking
        file_id: Pre-generated file_id (optional, generated if not provided)
        uc_config: Unity Catalog config
        delta_config: Delta table config
        spark: SparkSession
    """
    if not Path(volume_file_path).exists():
        raise FileNotFoundError(f"File not found: {volume_file_path}")

    if file_id is None:
        file_id = str(uuid4())
    original_filename = Path(volume_file_path).name

    print(f"Processing file: {original_filename} (file_id: {file_id})")

    print("Step 1: Reading CSV from volume...")
    df, new_schema = read_csv_from_volume(volume_file_path, spark, file_id, user_id)
    original_count = df.count()
    print(f"  - Read {original_count} rows, {len(df.columns)} columns")

    print("Step 2: Extracting metadata...")
    metadata = extract_metadata(df, volume_file_path)

    print("Step 3: Cleaning data...")
    cleaned_df = clean_data(df)
    cleaned_count = cleaned_df.count()
    removed_count = original_count - cleaned_count
    print(f"  - Removed {removed_count} rows (nulls, duplicates, trimmed)")

    print("Step 4: Saving as Delta table and updating metadata...")
    write_to_table_and_volume(
        df=cleaned_df,
        table_name=table_name,
        schema=new_schema,
        metadata=metadata,
        uc_config=uc_config,
        delta_config=delta_config,
        spark=spark,
    )
    print("  - Delta table created and metadata updated")

    delta_table_name = get_delta_table_name(file_id)

    return {
        "file_id": file_id,
        "original_filename": original_filename,
        "row_count_original": original_count,
        "row_count_cleaned": cleaned_count,
        "rows_removed": removed_count,
        "delta_table_name": delta_table_name,
        "delta_table_path": f"{delta_config.catalog_name}.{delta_config.schema_name}.{delta_table_name}",
        "status": "success",
    }
