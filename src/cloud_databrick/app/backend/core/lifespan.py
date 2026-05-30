"""FastAPI lifespan context manager for startup/shutdown."""

import logging
from contextlib import asynccontextmanager

from loguru import logger
from fastapi import FastAPI

from .config import settings
from ..services.flush_worker import flush_worker


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.remove()
    logger.add(
        logging.StreamHandler(),
        level=settings.log_level.upper(),
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
    )
    logger.info("=== Backend starting up ===")
    logger.debug(f"Logging configured with {settings.log_level.upper()} level")

    missing = settings.missing_required_fields()
    if missing:
        logger.warning(
            "Backend settings are not fully configured: {}", ", ".join(missing)
        )
        for field in missing:
            logger.debug(f"Missing config: {field}")
    else:
        logger.info("Backend settings loaded successfully")
        logger.debug(f"databricks_host: {settings.databricks_host}")
        logger.debug(f"uc_catalog: {settings.uc_catalog}")
        logger.debug(f"uc_schema: {settings.uc_schema}")
        logger.debug(f"uc_volume: {settings.uc_volume}")
        logger.debug(f"agent_endpoint_name: {settings.agent_endpoint_name}")
        logger.debug(f"ingestion_job_id: {settings.ingestion_job_id}")
        logger.debug(f"warehouse_id: {settings.warehouse_id}")
        logger.debug(f"log_level: {settings.log_level}")
        logger.debug(f"debug: {settings.debug}")

    flush_worker.start()
    logger.info("=== Lifespan setup complete ===")
    yield
    await flush_worker.stop()
    logger.info("=== Backend shutting down ===")
