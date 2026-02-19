"""FastAPI application entry point with Cloud Logging and GCS client integration.

This module bootstraps a GCP-native FastAPI service. All configuration is sourced
from environment variables or Secret Manager — never from hard-coded values.

Environment Variables:
    PROJECT_ID: GCP project ID (required).
    REGION: GCP region, e.g. ``us-central1`` (required).
    GCS_BUCKET: Default GCS bucket name for this service (required).
    LOG_LEVEL: Python logging level string; defaults to ``INFO``.
    PORT: HTTP port to bind; defaults to ``8080``.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import google.cloud.logging
from fastapi import FastAPI, HTTPException, status
from fastapi.responses import JSONResponse
from google.api_core import exceptions as gcp_exceptions
from google.cloud import storage
from google.cloud.logging.handlers import CloudLoggingHandler
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


# ── Settings ─────────────────────────────────────────────────────────────────

class Settings(BaseSettings):
    """Application settings sourced from environment variables.

    Attributes:
        project_id: GCP project ID that owns all resources.
        region: GCP region where this service is deployed.
        gcs_bucket: Default GCS bucket for reading/writing artefacts.
        log_level: Python logging level string.
        port: TCP port the HTTP server listens on.
    """

    project_id: str = Field(..., alias="PROJECT_ID")
    region: str = Field("us-central1", alias="REGION")
    gcs_bucket: str = Field(..., alias="GCS_BUCKET")
    log_level: str = Field("INFO", alias="LOG_LEVEL")
    port: int = Field(8080, alias="PORT")

    model_config = {"populate_by_name": True}


settings = Settings()  # type: ignore[call-arg]


# ── Logging ───────────────────────────────────────────────────────────────────

def _configure_logging() -> logging.Logger:
    """Configure structured Cloud Logging for the application.

    In Cloud Run / GKE the Cloud Logging handler emits structured JSON to the
    Cloud Logging API. Locally (ADC present), it falls back gracefully.

    Returns:
        A configured :class:`logging.Logger` instance for this module.
    """
    log_client = google.cloud.logging.Client(project=settings.project_id)
    handler = CloudLoggingHandler(log_client, name="{{ cookiecutter.project_slug }}")

    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, settings.log_level.upper(), logging.INFO))
    root_logger.addHandler(handler)

    return logging.getLogger(__name__)


logger = _configure_logging()


# ── GCS Client ────────────────────────────────────────────────────────────────

def get_gcs_client() -> storage.Client:
    """Return an authenticated GCS client using Application Default Credentials.

    Returns:
        An initialised :class:`google.cloud.storage.Client`.
    """
    return storage.Client(project=settings.project_id)


def read_blob(bucket_name: str, blob_name: str) -> bytes:
    """Download a GCS object and return its raw bytes.

    Args:
        bucket_name: Name of the GCS bucket (without ``gs://`` prefix).
        blob_name: Object path within the bucket, e.g. ``data/train.jsonl``.

    Returns:
        Raw blob content as :class:`bytes`.

    Raises:
        google.api_core.exceptions.NotFound: If the object does not exist.
        google.api_core.exceptions.Forbidden: If the service account lacks read access.
    """
    client = get_gcs_client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_name)

    logger.info(
        "Downloading GCS object",
        extra={
            "json_fields": {
                "bucket": bucket_name,
                "blob": blob_name,
                "severity": "INFO",
            }
        },
    )

    return blob.download_as_bytes()


def write_blob(bucket_name: str, blob_name: str, data: bytes, content_type: str = "application/octet-stream") -> str:
    """Upload bytes to a GCS object and return its public URI.

    Args:
        bucket_name: Destination GCS bucket name.
        blob_name: Destination object path within the bucket.
        data: Raw bytes to upload.
        content_type: MIME type of the object; defaults to
            ``application/octet-stream``.

    Returns:
        GCS URI of the uploaded object in the form ``gs://<bucket>/<blob>``.

    Raises:
        google.api_core.exceptions.Forbidden: If the service account lacks write access.
    """
    client = get_gcs_client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_name)
    blob.upload_from_string(data, content_type=content_type)

    uri = f"gs://{bucket_name}/{blob_name}"
    logger.info(
        "Uploaded GCS object",
        extra={"json_fields": {"uri": uri, "size_bytes": len(data), "severity": "INFO"}},
    )
    return uri


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """FastAPI lifespan handler: startup and shutdown logic.

    Args:
        app: The FastAPI application instance.

    Yields:
        Control back to FastAPI after startup completes.
    """
    logger.info(
        "Service starting",
        extra={
            "json_fields": {
                "project_id": settings.project_id,
                "region": settings.region,
                "gcs_bucket": settings.gcs_bucket,
                "severity": "INFO",
            }
        },
    )
    yield
    logger.info("Service shutting down", extra={"json_fields": {"severity": "INFO"}})


# ── Application ───────────────────────────────────────────────────────────────

app = FastAPI(
    title="{{ cookiecutter.project_name }}",
    description="{{ cookiecutter.project_description }}",
    version="0.1.0",
    lifespan=lifespan,
)


# ── Health endpoints ──────────────────────────────────────────────────────────

@app.get("/healthz", tags=["ops"], summary="Liveness probe")
async def healthz() -> dict[str, str]:
    """Return 200 OK when the process is alive.

    Returns:
        A JSON object with ``{"status": "ok"}``.
    """
    return {"status": "ok"}


@app.get("/readyz", tags=["ops"], summary="Readiness probe")
async def readyz() -> dict[str, str]:
    """Return 200 OK when the service is ready to serve traffic.

    Checks GCS connectivity as a dependency gate.

    Returns:
        A JSON object with ``{"status": "ready"}`` when healthy.

    Raises:
        HTTPException: 503 if a downstream dependency is unavailable.
    """
    try:
        client = get_gcs_client()
        client.get_bucket(settings.gcs_bucket)
    except gcp_exceptions.NotFound:
        # Bucket not found is acceptable for readiness — auth works
        pass
    except gcp_exceptions.GoogleAPIError as exc:
        logger.error(
            "Readiness check failed",
            extra={"json_fields": {"error": str(exc), "severity": "ERROR"}},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GCS connectivity check failed",
        ) from exc

    return {"status": "ready"}


# ── Example domain endpoint ───────────────────────────────────────────────────

class BlobRequest(BaseModel):
    """Request body for blob operations.

    Attributes:
        blob_name: GCS object path relative to the default bucket.
    """

    blob_name: str = Field(..., examples=["data/sample.json"])


class BlobResponse(BaseModel):
    """Response body for a successful blob read.

    Attributes:
        uri: Full GCS URI of the object.
        size_bytes: Size of the downloaded content in bytes.
    """

    uri: str
    size_bytes: int


@app.post(
    "/blobs/read",
    response_model=BlobResponse,
    tags=["storage"],
    summary="Read a GCS object from the default bucket",
)
async def read_blob_endpoint(request: BlobRequest) -> BlobResponse:
    """Download a GCS object from the service's default bucket.

    Args:
        request: A :class:`BlobRequest` containing the target blob name.

    Returns:
        A :class:`BlobResponse` with the GCS URI and content size.

    Raises:
        HTTPException: 404 if the object does not exist.
        HTTPException: 500 for other GCS errors.
    """
    try:
        data = read_blob(settings.gcs_bucket, request.blob_name)
    except gcp_exceptions.NotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Blob '{request.blob_name}' not found in bucket '{settings.gcs_bucket}'.",
        ) from exc
    except gcp_exceptions.GoogleAPIError as exc:
        logger.error(
            "GCS read error",
            extra={"json_fields": {"blob": request.blob_name, "error": str(exc), "severity": "ERROR"}},
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to read object from GCS.",
        ) from exc

    return BlobResponse(
        uri=f"gs://{settings.gcs_bucket}/{request.blob_name}",
        size_bytes=len(data),
    )


# ── Entrypoint ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",  # noqa: S104
        port=int(os.environ.get("PORT", "8080")),
        log_level=settings.log_level.lower(),
    )
