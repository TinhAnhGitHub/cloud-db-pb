"""Volume image service — read / delete images stored in Databricks UC Volumes."""

import base64
import json
from typing import Any

from databricks.sdk import WorkspaceClient
from loguru import logger


class VolumeImageService:
    """Resolve UC Volume image paths to base64 data URLs and clean up volume directories."""

    def __init__(
        self, workspace_client: WorkspaceClient, catalog: str, schema: str, volume: str
    ):
        self.wc = workspace_client
        self.catalog = catalog
        self.schema = schema
        self.volume = volume

    def resolve_image_paths(self, image_paths: list[str]) -> list[dict[str, Any]]:
        """Download images from UC Volume paths and return base64 data-URL dicts.

        Each returned dict matches the ``images`` schema the frontend expects:
        ``{type, mime_type, encoding, data, data_url, title}``.
        """
        results: list[dict[str, Any]] = []
        for path in image_paths:
            try:
                image_bytes = self._read_volume_file(path)
                if image_bytes is None:
                    continue
                b64 = base64.b64encode(image_bytes).decode("ascii")
                filename = path.rsplit("/", 1)[-1].replace(".png", "")
                results.append(
                    {
                        "type": "image",
                        "mime_type": "image/png",
                        "encoding": "base64",
                        "data": b64,
                        "data_url": f"data:image/png;base64,{b64}",
                        "title": filename,
                    }
                )
            except Exception:
                logger.warning(f"Failed to read image from volume: {path}")
        return results

    def resolve_tool_output(self, output: str) -> str:
        """Inspect a tool-output JSON string; if it contains ``image_paths``,
        download those images and replace the key with ``images`` containing
        base64 data-URL dicts, then return the updated JSON string.
        """
        try:
            parsed = json.loads(output)
        except (json.JSONDecodeError, TypeError):
            return output

        if not isinstance(parsed, dict) or "image_paths" not in parsed:
            return output

        image_paths = parsed.pop("image_paths")
        if isinstance(image_paths, list) and image_paths:
            images = self.resolve_image_paths(image_paths)
            parsed["images"] = images

        return json.dumps(parsed)

    def build_volume_base_path(self, user_id: str, session_id: str) -> str:
        return f"/Volumes/{self.catalog}/{self.schema}/{self.volume}/{user_id}/{session_id}"

    def delete_session_images(self, user_id: str, session_id: str) -> None:
        """Best-effort deletion of all images under a session's volume directory."""
        base = self.build_volume_base_path(user_id, session_id)
        try:
            directory = self.wc.files.list_directory_contents(base)
            for item in directory:
                if item.type.value == "FILE":
                    try:
                        self.wc.files.delete(item.path)
                    except Exception:
                        logger.debug(f"Failed to delete file {item.path}")
            try:
                self.wc.files.delete_directory_status(base)
            except Exception:
                pass
        except Exception:
            logger.debug(f"No volume directory to delete: {base}")

    def _read_volume_file(self, path: str) -> bytes | None:
        """Read a file from a UC Volume, returning its bytes."""
        try:
            resp = self.wc.files.download(path)
            data = resp.contents.read()
            logger.debug(f"Read {len(data)} bytes from volume: {path}")
            return data
        except Exception:
            logger.warning(f"Could not read volume file: {path}")
            return None
