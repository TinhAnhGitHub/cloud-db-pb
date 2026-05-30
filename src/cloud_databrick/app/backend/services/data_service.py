"""Data service — preview, column stats, export operations."""

from loguru import logger
from typing import Any

from ..repositories.dbsql_repo import DBSQLRepository


class DataService:
    """Handle data preview, column statistics, and export."""

    def __init__(self, dbsql_repo: DBSQLRepository):
        logger.info("Initializing DataService")
        self.repo = dbsql_repo
        logger.debug("DataService initialized successfully")

    def get_data_preview(
        self,
        table_path: str,
        page: int = 1,
        limit: int = 50,
        sort_by: str | None = None,
        sort_order: str = "asc",
    ) -> dict[str, Any]:
        """
        Get paginated preview of Delta table data.

        Returns FileDataResponse dict.
        """
        logger.info(
            f"=== get_data_preview: table={table_path}, page={page}, limit={limit} ==="
        )
        logger.debug(f"Sort: by={sort_by}, order={sort_order}")

        offset = (page - 1) * limit
        logger.debug(f"Offset calculated: {offset}")

        rows, columns, total = self.repo.get_table_preview(
            table_path=table_path,
            limit=limit,
            offset=offset,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        logger.info(
            f"Retrieved {len(rows)} rows, {len(columns)} columns, total={total}"
        )

        data = []
        for row in rows:
            row_array = [row.get(col) for col in columns]
            data.append(row_array)
        logger.debug(f"Converted {len(data)} rows to array format")

        pages = (total + limit - 1) // limit if limit > 0 else 0
        logger.debug(f"Total pages: {pages}")

        result = {
            "columns": columns,
            "data": data,
            "total_rows": total,
            "page": page,
            "pages": pages,
        }
        logger.info(f"=== get_data_preview complete: {len(data)} rows returned ===")
        return result
