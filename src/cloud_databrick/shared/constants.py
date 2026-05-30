"""Constants for Delta table naming and patterns."""

# Delta table naming pattern: cleaned_<file_id>
DELTA_TABLE_PREFIX = "cleaned_"


def get_delta_table_name(file_id: str) -> str:
    clean_id = file_id.replace("-", "").replace("_", "")[:12]
    return f"{DELTA_TABLE_PREFIX}{clean_id}"
