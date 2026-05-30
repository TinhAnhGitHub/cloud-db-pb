"""File management service — upload to Volume, trigger job, wait for result."""

import asyncio
import io
import json
import uuid
import time
from loguru import logger
from typing import Any, AsyncGenerator

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound

from ..repositories.dbsql_repo import DBSQLRepository
from ..core.config import settings
from ..core.utils import format_sse


class FileService:
    """Handle file upload to Volume and job orchestration."""

    MAX_FILE_SIZE = 100 * 1024 * 1024  # 100MB
    ALLOWED_EXTENSIONS = {".csv"}
    JOB_TIMEOUT = 480  # 8 minutes

    def __init__(
        self,
        workspace_client: WorkspaceClient,
        dbsql_repo: DBSQLRepository,
    ):
        logger.info("Initializing FileService")
        self.wc = workspace_client
        self.repo = dbsql_repo
        self.catalog = settings.uc_catalog
        self.schema = settings.uc_schema
        self.volume = settings.uc_volume
        self.ingestion_job_id = int(settings.ingestion_job_id)
        logger.debug(
            f"FileService config: catalog={self.catalog}, schema={self.schema}, volume={self.volume}, job_id={self.ingestion_job_id}"
        )
        logger.info("FileService initialized successfully")

    def _volume_file_path(self, user_id: str, filename: str) -> str:
        """Volume path for file (timestamp prefix to avoid collisions)."""
        ts = int(time.time() * 1000)
        safe_name = filename.replace(" ", "_")
        path = f"/Volumes/{self.catalog}/{self.schema}/{self.volume}/{user_id}/{ts}_{safe_name}"
        logger.debug(
            f"Generated volume path for user={user_id}, filename={filename}: {path}"
        )
        return path

    def validate_file(self, filename: str, file_size: int) -> tuple[bool, str]:
        """Validate file extension and size."""
        logger.debug(
            f"Validating file: filename={filename}, size={file_size} bytes ({file_size / (1024 * 1024):.2f} MB)"
        )

        ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        logger.debug(f"File extension: {ext}")

        if ext not in self.ALLOWED_EXTENSIONS:
            logger.warning(f"Invalid file type rejected: {ext} (filename={filename})")
            return False, f"Invalid file type: {ext}. Only .csv allowed."

        if file_size > self.MAX_FILE_SIZE:
            logger.warning(
                f"File too large rejected: {file_size / (1024 * 1024):.1f}MB > {self.MAX_FILE_SIZE / (1024 * 1024)}MB limit"
            )
            return (
                False,
                f"File too large: {file_size / (1024 * 1024):.1f}MB exceeds 100MB limit.",
            )

        logger.info(f"File validation passed: {filename}")
        return True, ""

    async def upload_files_async(
        self,
        user_id: str,
        files: list[tuple[str, bytes, int]],  # (filename, content, size)
    ) -> tuple[list[dict[str, Any]], list[tuple[str, str, int]]]:
        """
        Upload multiple files async: Volume upload + job trigger (no polling).

        Returns list of dicts with file_id, volume_path, run_id for SSE streaming.
        """
        logger.info(f"=== upload_files_async: user={user_id}, count={len(files)} ===")

        for i, (filename, content, size) in enumerate(files):
            valid, error_msg = self.validate_file(filename, size)
            if not valid:
                logger.error(f"File #{i} validation failed: {filename} - {error_msg}")
                raise ValueError(f"File {filename}: {error_msg}")

        results: list[dict] = []
        run_ids: list[tuple[str, str, int]] = []

        for i, (filename, content, size) in enumerate(files):
            logger.debug(f"Processing file #{i}: {filename}")
            file_id = str(uuid.uuid4())
            volume_path = self._volume_file_path(user_id, filename)

            try:
                file_handle = io.BytesIO(content)
                self.wc.files.upload(volume_path, file_handle, overwrite=True)
                logger.info(f"File #{i} uploaded to Volume: {volume_path}")
            except Exception as e:
                logger.error(f"Volume upload failed for {filename}: {e}")
                results.append(
                    {
                        "file_id": file_id,
                        "filename": filename,
                        "volume_path": volume_path,
                        "run_id": None,
                        "status": "error",
                        "message": f"Upload failed: {e}",
                    }
                )
                continue

            try:
                job_params = {
                    "catalog": self.catalog,
                    "schema": self.schema,
                    "volume_file_path": volume_path,
                    "user_id": user_id,
                    "file_id": file_id,  # Pass to job for metadata update
                }
                run = self.wc.jobs.run_now(
                    job_id=self.ingestion_job_id,
                    python_named_params=job_params,
                )
                run_id = run.run_id
                logger.info(f"Job triggered: file_id={file_id}, run_id={run_id}")

                results.append(
                    {
                        "file_id": file_id,
                        "filename": filename,
                        "volume_path": volume_path,
                        "run_id": run_id,
                        "status": "processing",
                    }
                )
                run_ids.append((file_id, filename, run_id))

            except Exception as e:
                logger.error(f"Job trigger failed for {filename}: {e}")

                results.append(
                    {
                        "file_id": file_id,
                        "filename": filename,
                        "volume_path": volume_path,
                        "run_id": None,
                        "status": "error",
                        "message": f"Job failed: {e}",
                    }
                )

        logger.info(f"=== upload_files_async complete: {len(run_ids)} jobs running ===")
        return results, run_ids

    def poll_job_status(self, run_id: int) -> dict[str, Any]:
        """
        Check single job status via Jobs API.

        Returns status dict with state, result (if complete).
        """
        logger.debug(f"poll_job_status: run_id={run_id}")

        try:
            run = self.wc.jobs.get_run(run_id)
            status = run.status

            if not status or not status.state:
                logger.warning(f"Run {run_id} has no status")
                return {"run_id": run_id, "state": "unknown"}

            state_value = status.state.value
            logger.debug(f"Run {run_id} state: {state_value}")

            result: dict[str, Any] = {"run_id": run_id, "state": state_value}

            if state_value == "TERMINATED":
                term_details = status.termination_details
                if term_details and term_details.type:
                    result_type = term_details.type.value
                    result["result_type"] = result_type

                    if result_type == "SUCCESS":
                        try:
                            if run.tasks and len(run.tasks) > 0:
                                task_run_id = run.tasks[0].run_id
                                logger.debug(
                                    f"Multi-task job, getting output from task run_id={task_run_id}"
                                )
                                output = self.wc.jobs.get_run_output(task_run_id)
                            else:
                                output = self.wc.jobs.get_run_output(run_id)

                            if output and output.notebook_output:
                                result_text = output.notebook_output.result or ""
                                try:
                                    parsed = json.loads(result_text)
                                    result["output"] = parsed
                                    logger.info(
                                        f"Job {run_id} SUCCESS (notebook): {parsed}"
                                    )
                                except json.JSONDecodeError:
                                    logger.warning(
                                        f"Job {run_id} notebook output not JSON"
                                    )
                                    result["output"] = {"raw": result_text}

                            elif output and output.logs:
                                logs = output.logs or ""
                                for line in logs.split("\n"):
                                    if "JOB_RESULT_JSON:" in line:
                                        json_str = line.split("JOB_RESULT_JSON:", 1)[
                                            1
                                        ].strip()
                                        try:
                                            parsed = json.loads(json_str)
                                            result["output"] = parsed
                                            logger.info(
                                                f"Job {run_id} SUCCESS (wheel): {parsed}"
                                            )
                                            break
                                        except json.JSONDecodeError:
                                            logger.warning(
                                                f"Job {run_id} wheel output not valid JSON"
                                            )
                                if "output" not in result:
                                    logger.debug(
                                        f"Job {run_id} logs contain no JOB_RESULT_JSON marker"
                                    )
                                    result["output"] = {}

                            else:
                                logger.warning(
                                    f"Job {run_id} has no notebook_output or logs"
                                )
                                result["output"] = {}
                        except Exception as e:
                            logger.warning(f"Could not get run output: {e}")
                            result["output"] = {}

                    elif result_type == "FAILED":
                        result["error"] = term_details.message or "Unknown error"
                        logger.error(f"Job {run_id} FAILED: {result['error']}")

                    elif result_type in ("TIMEDOUT", "CANCELED"):
                        result["error"] = f"Job {result_type}"
                        logger.error(f"Job {run_id} {result_type}")

            return result

        except Exception as e:
            logger.error(f"poll_job_status error: {e}")
            return {"run_id": run_id, "state": "error", "error": str(e)}

    async def generate_upload_sse(
        self,
        user_id: str,
        files: list[tuple[str, bytes, int]],
    ) -> AsyncGenerator[str, None]:
        """
        SSE streaming for multi-file upload progress.

        Events:
        - upload_start: {file_ids, total}
        - file_uploaded: {file_id, filename, volume_path}
        - job_started: {file_id, run_id, status}
        - file_complete: {file_id, status, delta_table, row_count}
        - file_error: {file_id, message}
        - upload_complete: {success, errors, files}
        """
        logger.info(f"=== generate_upload_sse: user={user_id}, files={len(files)} ===")

        upload_results, run_ids = await self.upload_files_async(user_id, files)

        file_ids = [r["file_id"] for r in upload_results]
        logger.debug(f"File IDs: {file_ids}")

        yield format_sse("upload_start", {"file_ids": file_ids, "total": len(files)})
        logger.debug("Sent upload_start event")

        for result in upload_results:
            yield format_sse(
                "file_uploaded",
                {
                    "file_id": result["file_id"],
                    "filename": result["filename"],
                    "volume_path": result["volume_path"],
                },
            )
            if result["run_id"]:
                yield format_sse(
                    "job_started",
                    {
                        "file_id": result["file_id"],
                        "run_id": result["run_id"],
                        "status": "processing",
                    },
                )
            else:
                yield format_sse(
                    "file_error",
                    {
                        "file_id": result["file_id"],
                        "message": result.get("message", "Job trigger failed"),
                    },
                )

        success_count = 0
        error_count = 0
        final_results = []

        RUNNING_STATES = {
            "BLOCKED",
            "PENDING",
            "QUEUED",
            "RUNNING",
            "TERMINATING",
            "WAITING",
        }
        poll_interval = 3
        max_interval = 15
        timeout_per_job = self.JOB_TIMEOUT

        pending_jobs = [
            (file_id, filename, run_id, time.time())
            for file_id, filename, run_id in run_ids
        ]
        logger.debug(f"Jobs to poll: {len(pending_jobs)}")

        while pending_jobs:
            logger.debug(f"Polling {len(pending_jobs)} remaining jobs")

            for i, (file_id, filename, run_id, start_time) in enumerate(pending_jobs):
                elapsed = time.time() - start_time

                if elapsed > timeout_per_job:
                    logger.error(f"Job timeout: run_id={run_id}")
                    yield format_sse(
                        "file_error",
                        {
                            "file_id": file_id,
                            "message": "Job timeout",
                        },
                    )
                    error_count += 1
                    pending_jobs.remove((file_id, filename, run_id, start_time))
                    continue

                job_status = self.poll_job_status(run_id)
                state = job_status.get("state")

                if state in RUNNING_STATES:
                    logger.debug(f"Job {run_id} still running (elapsed={elapsed:.1f}s)")
                    continue

                if state == "TERMINATED":
                    result_type = job_status.get("result_type")

                    if result_type == "SUCCESS":
                        output = job_status.get("output", {})
                        delta_table_path = output.get("delta_table_path", "")
                        row_count = output.get("row_count_cleaned", 0)

                        logger.info(
                            f"Job complete: file_id={file_id}, delta={delta_table_path}"
                        )
                        yield format_sse(
                            "file_complete",
                            {
                                "file_id": file_id,
                                "status": "ready",
                                "delta_table_path": delta_table_path,
                                "row_count": row_count,
                            },
                        )
                        success_count += 1
                        final_results.append(
                            {
                                "file_id": file_id,
                                "filename": filename,
                                "status": "ready",
                            }
                        )

                    else:
                        error_msg = job_status.get("error", "Unknown error")
                        logger.error(
                            f"Job failed: file_id={file_id}, error={error_msg}"
                        )
                        yield format_sse(
                            "file_error",
                            {
                                "file_id": file_id,
                                "message": error_msg,
                            },
                        )
                        error_count += 1

                    pending_jobs.remove((file_id, filename, run_id, start_time))

            if pending_jobs:
                logger.debug(f"Waiting {poll_interval}s before next poll")
                await asyncio.sleep(poll_interval)
                poll_interval = min(poll_interval + 2, max_interval)

        yield format_sse(
            "upload_complete",
            {
                "success": success_count,
                "errors": error_count,
                "files": final_results,
            },
        )
        logger.info(
            f"=== generate_upload_sse complete: {success_count} success, {error_count} errors ==="
        )

    def _extract_filename_from_path(self, volume_path: str) -> str:
        """Extract original filename from volume_path (format: ts_filename)."""
        logger.debug(f"Extracting filename from path: {volume_path}")

        if not volume_path:
            logger.debug("Empty path, returning empty string")
            return ""

        # Path format: /Volumes/.../user_id/ts_filename
        parts = volume_path.split("/")
        logger.debug(f"Path parts: {len(parts)}")

        if len(parts) > 0:
            last_part = parts[-1]
            logger.debug(f"Last part: {last_part}")

            # Remove timestamp prefix (format: 1234567890_filename.csv)
            if "_" in last_part:
                filename = last_part.split("_", 1)[1]
                logger.debug(f"Extracted filename: {filename}")
                return filename
            logger.debug(f"No underscore found, returning full last part: {last_part}")
            return last_part

        logger.warning(f"Could not extract filename from: {volume_path}")
        return ""

    def list_files(
        self,
        user_id: str,
        page: int = 1,
        limit: int = 20,
        status: str | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        """List files from metadata table."""
        logger.info(
            f"=== list_files for user={user_id}, page={page}, limit={limit} ==="
        )
        logger.debug(f"Filters: status={status}, search={search}")

        offset = (page - 1) * limit
        logger.debug(f"Offset: {offset}")

        rows, total = self.repo.list_file_metadata(
            user_id=user_id,
            limit=limit,
            offset=offset,
            status=status,
            search=search,
        )
        logger.info(f"Query returned {len(rows)} rows, total={total}")

        files = []
        for i, row in enumerate(rows):
            columns_raw = row.get("columns", [])
            columns = list(columns_raw) if columns_raw else []
            filename = self._extract_filename_from_path(row.get("volume_path", ""))

            file_dict = {
                "file_id": row.get("file_id"),
                "user_id": row.get("user_id"),
                "original_filename": filename,
                "volume_path": row.get("volume_path"),
                "delta_table_path": row.get("delta_table_path"),
                "row_count": row.get("row_count"),
                "columns": columns,
                "status": row.get("status"),
                "uploaded_at": row.get("uploaded_at"),
                "processed_at": row.get("processed_at"),
            }
            logger.debug(
                f"File #{i}: id={file_dict['file_id']}, filename={filename}, status={file_dict['status']}"
            )
            files.append(file_dict)

        pages = (total + limit - 1) // limit if limit > 0 else 0
        logger.info(f"=== list_files complete: {len(files)} files, {pages} pages ===")

        return {
            "files": files,
            "total": total,
            "page": page,
            "pages": pages,
        }

    def get_file(self, file_id: str, user_id: str) -> dict[str, Any] | None:
        """Get file metadata."""
        logger.info(f"=== get_file: file_id={file_id}, user_id={user_id} ===")

        row = self.repo.get_file_metadata(file_id, user_id)

        if not row:
            logger.warning(
                f"No metadata found for file_id={file_id}, user_id={user_id}"
            )
            return None

        logger.debug(f"Raw metadata row: {row}")

        columns_raw = row.get("columns", [])
        columns = list(columns_raw) if columns_raw else []
        filename = self._extract_filename_from_path(row.get("volume_path", ""))

        result = {
            "file_id": row.get("file_id"),
            "user_id": row.get("user_id"),
            "original_filename": filename,
            "volume_path": row.get("volume_path"),
            "delta_table_path": row.get("delta_table_path"),
            "row_count": row.get("row_count"),
            "columns": columns,
            "status": row.get("status"),
            "uploaded_at": row.get("uploaded_at"),
            "processed_at": row.get("processed_at"),
        }

        logger.info(
            f" Found file: id={file_id}, filename={filename}, status={result['status']}"
        )
        logger.debug(f"Full file metadata: {result}")
        return result

    def delete_file(self, file_id: str, user_id: str) -> dict[str, Any]:
        """Delete file: Delta table, Volume file, metadata."""
        logger.info(f"=== delete_file: file_id={file_id}, user_id={user_id} ===")

        row = self.repo.get_file_metadata(file_id, user_id)
        if not row:
            logger.error(f"File not found for deletion: file_id={file_id}")
            raise ValueError("File not found")

        logger.debug(f"File to delete: {row}")

        delta_table_path = row.get("delta_table_path")
        if delta_table_path:
            logger.info(f"Step 1: Dropping Delta table: {delta_table_path}")
            try:
                self.repo.drop_table(delta_table_path)
                logger.info(f" Dropped table: {delta_table_path}")
            except Exception as e:
                logger.warning(f" Drop table failed: {e}")
        else:
            logger.debug("No Delta table path, skipping drop")

        volume_path = row.get("volume_path")
        if volume_path:
            logger.info(f"Step 2: Deleting Volume file: {volume_path}")
            try:
                self.wc.files.delete(volume_path)
                logger.info(f" Deleted volume file: {volume_path}")
            except NotFound:
                logger.debug(f"Volume file already deleted: {volume_path}")
            except Exception as e:
                logger.warning(f" Delete volume failed: {e}")
        else:
            logger.debug("No volume path, skipping file delete")

        logger.info(f"Step 3: Deleting metadata row for file_id={file_id}")
        self.repo.delete_file_metadata(file_id, user_id)
        logger.info(" Metadata deleted")

        logger.info(f"=== delete_file complete: file_id={file_id} ===")
        return {"success": True, "message": "File deleted"}

    def get_file_for_chat(self, file_id: str, user_id: str) -> dict[str, Any] | None:
        """Get file metadata for chat."""
        logger.info(f"=== get_file_for_chat: file_id={file_id}, user_id={user_id} ===")

        row = self.repo.get_file_metadata(file_id, user_id)

        if not row:
            logger.warning(f"No file found for chat: file_id={file_id}")
            return None

        columns_raw = row.get("columns", [])
        columns = list(columns_raw) if columns_raw else []

        result = {
            "file_id": row.get("file_id"),
            "delta_table_path": row.get("delta_table_path"),
            "status": row.get("status"),
            "columns": columns,
            "row_count": row.get("row_count"),
        }

        logger.info(
            f" File for chat: id={file_id}, status={result['status']}, delta_table={result['delta_table_path']}"
        )
        logger.debug(
            f"Chat file details: columns={len(columns)}, row_count={result['row_count']}"
        )
        return result
