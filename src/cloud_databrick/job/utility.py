"""
Contain the utility and helpers for Data Management and Job Run
"""

from pyspark.sql import DataFrame, SparkSession

from cloud_databrick.shared.config import UnityCatalogConfig, DeltaTableConfig


def read_table(
    uc_config: UnityCatalogConfig,
    source_table: str,
    spark: SparkSession,
) -> DataFrame:
    """Reads a table from the Unity Catalog and returns it as a DataFrame.

    Args:
        uc_config (config.UnityCatalogConfig): Configuration for Unity Catalog.
        source_table (str): Name of the source table.
        spark (SparkSession): The Spark session.

    Returns:
        DataFrame: The resulting DataFrame from the table.
    """
    source_table_path = f"{uc_config.catalog_name}.{uc_config.schema_name} \
        .{source_table}"

    df = spark.table(source_table_path)
    return df


def get_uc_path(uc_config: UnityCatalogConfig, table_name: str) -> str:
    return f"{uc_config.catalog_name}.{uc_config.schema_name}.{table_name}"


def get_delta_table_path(delta_config: DeltaTableConfig, table_name: str) -> str:
    """Get full UC path for a Delta table.

    Args:
        delta_config: Delta table configuration
        table_name: Name of the Delta table

    Returns:
        str: Full UC path like catalog.schema.table_name
    """
    return f"{delta_config.catalog_name}.{delta_config.schema_name}.{table_name}"


def save_as_delta_table(
    df: DataFrame,
    delta_config: DeltaTableConfig,
    table_name: str,
    spark: SparkSession,
    overwrite: bool = True,
) -> str:
    """Save DataFrame as a Delta table in Unity Catalog.

    Args:
        df: The DataFrame to save
        delta_config: Delta table configuration
        table_name: Name for the Delta table
        spark: SparkSession
        overwrite: Whether to overwrite existing table (default True)

    Returns:
        str: The full UC path of the created Delta table
    """
    table_path = get_delta_table_path(delta_config, table_name)
    spark.sql(
        f"CREATE SCHEMA IF NOT EXISTS {delta_config.catalog_name}.{delta_config.schema_name}"
    )
    df.write.mode("overwrite" if overwrite else "append").format("delta").saveAsTable(
        table_path
    )
    return table_path


def save_table_from_df(
    df: DataFrame,
    uc_config: UnityCatalogConfig,
    table_name: str,
    spark: SparkSession,
    drop_existing_table: bool = False,
    overwrite_existing_table: bool = False,
):
    """Create a table from a Spark DataFrame.

    Args:
        df (DataFrame): The DataFrame to create the table from.
        uc_config (config.UnityCatalogConfig): The unity catalog config to use.
        table_name (str): The name of the table to create.
        spark (SparkSession): The Spark session.
        drop_existing_table (bool): Whether to drop the table if it already exists.
            Defaults to False.
        overwrite_existing_table (bool): Whether to overwrite the table if it already exists.
            Defaults to False.

    Returns:
        None
    """
    if drop_existing_table and overwrite_existing_table:
        raise ValueError(
            "Cannot specify both drop_existing_table and overwrite_existing_table as True."
        )

    table_path = get_uc_path(uc_config, table_name)

    if drop_existing_table:
        spark.sql(f"DROP TABLE IF EXISTS {table_path}")
        df.write.saveAsTable(table_path)
    elif overwrite_existing_table:
        df.write.mode("overwrite").saveAsTable(table_path)
    else:
        table_exists = (
            spark.sql(
                f"SHOW TABLES IN {uc_config.catalog_name}.{uc_config.schema_name} LIKE \
                    '{table_name}'"
            ).count()
            > 0
        )
        if table_exists:
            raise ValueError(f"""Table '{table_path}' already exists. Set drop_existing_table=True
                or overwrite_existing_table=True.""")

        df.write.saveAsTable(table_path)


def update_table_from_df(
    df: DataFrame,
    uc_config: UnityCatalogConfig,
    table_name: str,
) -> None:
    """Update a table from a Spark DataFrame by appending new data.

    Args:
        df (DataFrame): The DataFrame to append to the table.
        uc_config (config.UnityCatalogConfig): The unity catalog config to use.
        table_name (str): The name of the table to update.

    Returns:
        None
    """
    df.write.mode("append").saveAsTable(
        f"{uc_config.catalog_name}.{uc_config.schema_name}.{table_name}"
    )


def add_primary_key(
    uc_config: UnityCatalogConfig,
    table_name: str,
    primary_key_column: str | list,
    spark: SparkSession,
) -> None:
    """Adds a primary key constraint to a specified table in Unity Catalog using SQL.

    Also sets the primary key column(s) to NOT NULL.
    Supports both single column and composite primary keys.

    Args:
        uc_config (UnityCatalogConfig): Unity Catalog configuration.
        table_name (str): The name of the table.
        primary_key_column (str | list): The column(s) to set as the primary key.
        spark (SparkSession): The Spark session.

    Returns:
        None
    """
    table_path = get_uc_path(uc_config, table_name)

    columns = (
        [primary_key_column]
        if isinstance(primary_key_column, str)
        else primary_key_column
    )

    try:
        for column in columns:
            set_not_null_sql = (
                f"ALTER TABLE {table_path} ALTER COLUMN {column} SET NOT NULL"
            )
            spark.sql(set_not_null_sql)

        columns_str = ", ".join(columns)
        add_pk_sql = f"ALTER TABLE {table_path} ADD CONSTRAINT {table_name}_pk PRIMARY KEY ({columns_str})"
        spark.sql(add_pk_sql)
    except Exception as e:
        raise Exception(f"Failed to add primary key: {e}") from e


def add_foreign_key(
    uc_config: UnityCatalogConfig,
    table_name: str,
    foreign_key_column: str,
    referenced_table: str,
    referenced_column: str,
    spark: SparkSession,
) -> None:
    """Adds a foreign key constraint to a specified table in Unity Catalog using SQL.

    Args:
        uc_config (config.UnityCatalogConfig): The Unity Catalog configuration.
        table_name (str): The name of the table to add the foreign key to.
        foreign_key_column (str): The column in the table to set as the foreign key.
        referenced_table (str): The referenced table name (should be fully qualified).
        referenced_column (str): The column in the referenced table.
        spark (SparkSession): The Spark session.

    Returns:
        None
    """
    table_path = get_uc_path(uc_config, table_name)
    fk_constraint_name = f"{table_name}_{foreign_key_column}_fk"
    add_fk_sql = (
        f"ALTER TABLE {table_path} ADD CONSTRAINT {fk_constraint_name} "
        f"FOREIGN KEY ({foreign_key_column}) REFERENCES {referenced_table}({referenced_column})"
    )
    try:
        spark.sql(add_fk_sql)
    except Exception as e:
        raise Exception(f"Failed to add foreign key: {e}") from e


def upsert_metadata_record(
    schema_dict: dict,
    uc_config: UnityCatalogConfig,
    table_name: str,
    spark: SparkSession,
) -> None:
    """Upsert a metadata record into the tracking table.

    If a record with the same file_id exists (inserted by backend for SSE),
    updates it with processing results. Otherwise, inserts new record.

    Args:
        schema_dict: Dict with file metadata (file_id, delta_table_path, row_count, columns, etc.)
        uc_config: Unity Catalog configuration
        table_name: Name of the metadata tracking table
        spark: SparkSession

    Returns:
        None
    """
    full_table_path = get_uc_path(uc_config, table_name)
    file_id = schema_dict["file_id"]

    table_exists = (
        spark.sql(
            f"SHOW TABLES IN {uc_config.catalog_name}.{uc_config.schema_name} LIKE '{table_name}'"
        ).count()
        > 0
    )

    if not table_exists:
        spark.sql(
            f"CREATE SCHEMA IF NOT EXISTS {uc_config.catalog_name}.{uc_config.schema_name}"
        )
        spark.sql(f"""
            CREATE TABLE IF NOT EXISTS {full_table_path} (
                file_id STRING NOT NULL,
                user_id STRING NOT NULL,
                volume_path STRING,
                delta_table_path STRING,
                row_count INT,
                columns ARRAY<STRING>,
                status STRING,
                uploaded_at STRING,
                processed_at STRING,
                metadata MAP<STRING, STRING>
            )
        """)

    existing_record = spark.sql(
        f"SELECT file_id FROM {full_table_path} WHERE file_id = '{file_id}'"
    ).count()

    if existing_record > 0:
        columns_array = (
            ", ".join(repr(c) for c in schema_dict.get("columns", []))
            if schema_dict.get("columns")
            else ""
        )
        delta_path = schema_dict.get("delta_table_path", "")
        row_count = schema_dict.get("row_count", 0)
        processed_at = schema_dict.get("processed_at", "")

        spark.sql(f"""
            UPDATE {full_table_path}
            SET delta_table_path = '{delta_path}',
                row_count = {row_count},
                columns = array({columns_array}),
                status = 'ready',
                processed_at = '{processed_at}'
            WHERE file_id = '{file_id}'
        """)
    else:
        from pyspark.sql.types import (
            StructType,
            StructField,
            StringType,
            IntegerType,
            ArrayType,
            MapType,
        )

        pyspark_schema = StructType(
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

        record = spark.createDataFrame([schema_dict], schema=pyspark_schema)
        record.write.mode("append").saveAsTable(full_table_path)
