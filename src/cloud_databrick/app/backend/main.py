"""FastAPI backend entrypoint for the Databricks App."""

from datetime import datetime
from loguru import logger
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import ROUTERS
from .core.lifespan import lifespan


app = FastAPI(
    title="Cloud Databrick App Backend",
    description="Data Analyst Agent backend — FastAPI proxy to Databricks resources",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

logger.debug("FastAPI app created")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=False,
)
logger.debug("CORS middleware configured")

for router in ROUTERS:
    app.include_router(router)
logger.debug(f"Registered {len(ROUTERS)} routers")


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    logger.error(
        "HTTP {} — {} — path: {}", exc.status_code, exc.detail, request.url.path
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": "HTTP Exception",
            "detail": exc.detail,
            "status_code": exc.status_code,
            "timestamp": datetime.utcnow().isoformat(),
            "path": str(request.url.path),
        },
    )


@app.get("/api/health", tags=["health"])
async def health():
    """Health check endpoint."""
    logger.debug("Health check requested")
    response = {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "version": "0.1.0",
    }
    logger.debug(f"Health check response: {response}")
    return response


dist_dir = Path(__file__).resolve().parent.parent / "dist"
if dist_dir.exists():
    app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="frontend")
    logger.info(f"Frontend static files mounted from: {dist_dir}")
else:
    logger.debug(f"No frontend dist directory at: {dist_dir}")
