# syntax=docker/dockerfile:1.7
# =============================================================================
#  {{ cookiecutter.project_name }} — Production Dockerfile
#
#  Target registries: Artifact Registry
#    <region>-docker.pkg.dev/<project_id>/{{ cookiecutter.artifact_registry_repo }}/{{ cookiecutter.project_slug }}-api:<tag>
#
#  Build targets:
#    builder  — installs Python dependencies
#    runtime  — lean, non-root production image
#
#  Build with BuildKit enabled (required for --mount=type=cache):
#    DOCKER_BUILDKIT=1 docker build -t <image> .
# =============================================================================

# ── Stage 1: builder ─────────────────────────────────────────────────────────
FROM python:{{ cookiecutter.python_version }}-slim AS builder

WORKDIR /build

# Install OS build tools needed to compile C extensions.
# These do NOT appear in the final runtime image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# Use BuildKit cache mount to speed up repeated builds.
# pip installs into /install so we can COPY only that prefix into runtime.
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install \
        --no-warn-script-location \
        --prefix=/install \
        -r requirements.txt


# ── Stage 2: runtime ─────────────────────────────────────────────────────────
FROM python:{{ cookiecutter.python_version }}-slim AS runtime

# Security: create a dedicated non-root user.
RUN groupadd --gid 1001 appgroup \
    && useradd \
        --uid 1001 \
        --gid appgroup \
        --no-create-home \
        --shell /sbin/nologin \
        appuser

WORKDIR /app

# Copy compiled packages from builder; no build tools included.
COPY --from=builder /install /usr/local

# Copy application source.
COPY src/ ./src/

# Ensure Python output streams immediately to Cloud Logging (no buffering).
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    # Cloud Run / GKE default port — override with PORT env var at runtime.
    PORT=8080

# Drop to non-root user.
USER appuser

# Expose the default port; the actual bind port is controlled by $PORT.
EXPOSE 8080

# Healthcheck for local docker run / Compose. K8s uses probe endpoints instead.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8080}/healthz || exit 1

# Honour the PORT environment variable injected by Cloud Run / GKE.
CMD ["sh", "-c", "uvicorn src.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1"]
