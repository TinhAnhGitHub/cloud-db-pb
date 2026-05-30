"""
Entry point for the CSV ingestion job on Databricks.
named_parameters are passed via sys.argv as --key=value format.
"""

import json
from pyspark.sql import SparkSession
from loguru import logger
import argparse

from cloud_databrick.job.processor import process_csv
from cloud_databrick.shared.config import UnityCatalogConfig, DeltaTableConfig


def main():
    """
    Process CSV file from volume path to Delta table.

    Parameters passed via sys.argv (--key=value format from named_parameters):
        --catalog: Unity Catalog catalog name
        --schema: Unity Catalog schema name
        --volume_file_path: Path to the CSV file in volume
        --user_id: User ID for tracking
        --file_id: (Optional) Pre-generated file_id from backend
    """
    parser = argparse.ArgumentParser(description="CSV Ingestion Job")
    parser.add_argument("--catalog", required=True, help="Unity Catalog catalog name")
    parser.add_argument("--schema", required=True, help="Unity Catalog schema name")
    parser.add_argument(
        "--volume_file_path", default="", help="Path to CSV file in volume"
    )
    parser.add_argument("--user_id", default="", help="User ID for tracking")
    parser.add_argument(
        "--file_id", default=None, help="Pre-generated file_id from backend"
    )

    args = parser.parse_args()

    logger.info(
        f"Starting CSV processing: catalog='{args.catalog}', schema='{args.schema}', volume_file_path='{args.volume_file_path}', user_id='{args.user_id}', file_id='{args.file_id}'"
    )

    spark = SparkSession.builder.getOrCreate()

    uc_config = UnityCatalogConfig(
        catalog_name=args.catalog,
        schema_name=args.schema,
    )

    delta_config = DeltaTableConfig(
        catalog_name=args.catalog,
        schema_name=args.schema,
    )

    result = process_csv(
        volume_file_path=args.volume_file_path,
        user_id=args.user_id,
        file_id=args.file_id,
        uc_config=uc_config,
        delta_config=delta_config,
        spark=spark,
        table_name="data_analyst_uploaded_csv",
    )

    logger.info(f"Processing completed: {result}")
    print(f"JOB_RESULT_JSON: {json.dumps(result)}")
    return result
