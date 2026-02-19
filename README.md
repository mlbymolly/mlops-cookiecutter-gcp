# Cursor GCP MLOps Blueprint

A production-ready cookiecutter template and Cursor AI ruleset for bootstrapping
GCP-native ML microservices. Everything is optimised for **Vertex AI**, **GKE**,
**Cloud Run**, and **Artifact Registry**.

---

## What's Inside

```
.
├── .cursor/
│   └── rules/
│       ├── productionizer.md   # Vertex AI, structured logging, Secret Manager
│       ├── docker-expert.md    # Artifact Registry, multi-stage builds, GKE/Cloud Run
│       ├── cicd-architect.md   # Cloud Build + GitHub Actions (WIF), Artifact Registry
│       └── k8s-specialist.md   # GKE Workload Identity, HPA/VPA, annotations
├── .cursorrules                # Global persona: GCP MLOps Expert
├── .vscode/
│   └── extensions.json         # Recommended VS Code / Cursor extensions incl. Cloud Code
├── cookiecutter.json           # Template variables
└── {{cookiecutter.project_slug}}/
    ├── src/
    │   └── main.py             # FastAPI + Cloud Logging + GCS client boilerplate
    ├── terraform/
    │   ├── main.tf             # GCS bucket + Artifact Registry + IAM
    │   └── variables.tf
    ├── cloudbuild.yaml         # Cloud Build CI/CD pipeline
    ├── Dockerfile              # Multi-stage build targeting Artifact Registry
    └── requirements.txt        # Pinned GCP + FastAPI dependencies
```

---

## Prerequisites

| Tool | Minimum Version | Install |
|---|---|---|
| `gcloud` CLI | 473.0.0 | [Install guide](https://cloud.google.com/sdk/docs/install) |
| `python` | 3.10 | [python.org](https://www.python.org/downloads/) |
| `terraform` | 1.7 | [terraform.io](https://developer.hashicorp.com/terraform/downloads) |
| `cookiecutter` | 2.6 | `pip install cookiecutter` |
| `docker` | 24+ with BuildKit | [docs.docker.com](https://docs.docker.com/get-docker/) |
| `ruff` | 0.9+ | `pip install ruff` |

---

## Step 1 — Authenticate with GCP

Cursor's AI features interact with GCP resources through the **Application Default
Credentials (ADC)** chain. Run this once per machine (or when credentials expire):

```bash
gcloud auth application-default login
```

This opens a browser window and writes credentials to
`~/.config/gcloud/application_default_credentials.json`. All GCP SDKs
(`google-cloud-storage`, `google-cloud-logging`, `google-cloud-aiplatform`, etc.) pick
these up automatically — no service-account JSON files required.

> **Verify your ADC identity:**
> ```bash
> gcloud auth application-default print-access-token | head -c 20
> # Should print the first 20 characters of a valid access token
> ```

### Quota project (optional but recommended)

If you see `BILLING_NOT_ENABLED` errors when making API calls, associate your ADC
with a billing-enabled quota project:

```bash
gcloud auth application-default set-quota-project YOUR_PROJECT_ID
```

---

## Step 2 — Bootstrap a New Service

```bash
# Install cookiecutter
pip install cookiecutter

# Scaffold from this template (local path)
cookiecutter path/to/cursor-gcp-mlops-blueprint

# Or directly from GitHub
cookiecutter gh:YOUR_ORG/cursor-gcp-mlops-blueprint
```

You will be prompted for:

| Variable | Default | Description |
|---|---|---|
| `project_name` | My GCP ML Service | Human-readable service name |
| `project_slug` | auto-derived | Lowercase, underscore-separated identifier |
| `project_id` | — | Your GCP project ID |
| `region` | `us-central1` | GCP region for all resources |
| `artifact_registry_repo` | `ml-images` | Artifact Registry repository ID |
| `gcp_service` | `Cloud Run` | Primary compute target |
| `python_version` | `3.10` | Python version in Docker image |

---

## Step 3 — Provision GCP Infrastructure

```bash
cd YOUR_PROJECT_SLUG/terraform

# Initialise providers and backend
terraform init

# Preview changes
terraform plan \
  -var="project_id=YOUR_PROJECT_ID" \
  -var="project_slug=YOUR_PROJECT_SLUG"

# Apply (creates GCS bucket, Artifact Registry repo, service accounts, IAM)
terraform apply \
  -var="project_id=YOUR_PROJECT_ID" \
  -var="project_slug=YOUR_PROJECT_SLUG"
```

### What Terraform creates

- **GCS bucket** — `<project_id>-<project_slug>-artifacts` with versioning, lifecycle
  policies (NEARLINE after 1 year, COLDLINE after 2 years), and uniform bucket-level
  access.
- **Artifact Registry repository** — `<project_slug>-images` in the specified region
  with cleanup policies (keep last 10 tagged, delete untagged after 7 days).
- **Service account** — `<project_slug>-app-sa` with `storage.objectUser`,
  `logging.logWriter`, and `monitoring.metricWriter` roles.
- **Cloud Build IAM binding** — grants the Cloud Build SA `artifactregistry.writer`.
- **API enablement** — Storage, Artifact Registry, Cloud Run, GKE, Vertex AI,
  Secret Manager, Logging, Monitoring, Cloud Build.

---

## Step 4 — Local Development

```bash
cd YOUR_PROJECT_SLUG

# Create virtualenv and install deps
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt

# Lint and format
ruff check .
ruff format .

# Run tests
pytest tests/ -v

# Run API locally (ADC credentials used automatically via google.auth.default())
export PROJECT_ID=your-project-id
export GCS_BUCKET=your-bucket-name
uvicorn src.main:app --reload --port 8080
```

---

## Step 5 — Build & Push Container Image

```bash
# Authenticate Docker to Artifact Registry (one-time per region)
gcloud auth configure-docker us-central1-docker.pkg.dev

# Build with BuildKit enabled
DOCKER_BUILDKIT=1 docker build \
  -t us-central1-docker.pkg.dev/YOUR_PROJECT_ID/ml-images/YOUR_SLUG-api:local \
  .

# Push to Artifact Registry
docker push us-central1-docker.pkg.dev/YOUR_PROJECT_ID/ml-images/YOUR_SLUG-api:local
```

> **Never push to `gcr.io` (Container Registry) — it is deprecated.**
> Always use `<region>-docker.pkg.dev/...` (Artifact Registry).

---

## Step 6 — CI/CD

### Option A: Google Cloud Build

1. Connect your repository to Cloud Build in the GCP Console
   (`Cloud Build → Triggers → Connect Repository`).
2. Create a trigger pointing at `cloudbuild.yaml` in the repository root.
3. Set substitution variables in the trigger:
   `_REGION`, `_REPO`, `_IMAGE`, `_CLOUD_RUN_SVC`.
4. Push to `main` — the pipeline lints, tests, builds, pushes, and deploys.

### Option B: GitHub Actions

1. Set up Workload Identity Federation — see `.cursor/rules/cicd-architect.md`
   for the complete `gcloud` bootstrap script.
2. Add repository variables: `GCP_PROJECT_ID`, `GCP_PROJECT_NUMBER`, `GCP_REGION`.
3. The `ci-cd.yml` workflow runs automatically on push to `main`:
   lint → unit tests → Docker build → Artifact Registry push → Cloud Run deploy.

---

## Cursor AI Rules Reference

| Rule file | When it activates |
|---|---|
| `productionizer.md` | Refactoring training code, logging, Secret Manager config |
| `docker-expert.md` | Writing or reviewing Dockerfiles |
| `cicd-architect.md` | Designing Cloud Build or GitHub Actions pipelines |
| `k8s-specialist.md` | Writing Kubernetes manifests for GKE |
| `.cursorrules` | Always active — enforces the GCP-First persona globally |

---

## Linting

This project uses **Ruff** exclusively. No `flake8`, `pylint`, or standalone `black`.

```bash
# Check for issues
ruff check .

# Auto-fix safe issues
ruff check --fix .

# Format all files (replaces black)
ruff format .
```

Ruff configuration lives in `pyproject.toml` under `[tool.ruff]`.

---

## Security Notes

- **Never commit** `service_account.json`, `.env`, or any file containing credentials.
- Use `gcloud auth application-default login` locally (ADC).
- Use **Workload Identity** in GKE and **Workload Identity Federation** in GitHub Actions.
- Secrets (DB passwords, API tokens) go in **Secret Manager** — not in env vars or
  config files committed to the repo.
- Artifact Registry **vulnerability scanning** is enabled automatically via Terraform.

---

## Useful `gcloud` Commands

```bash
# List images in Artifact Registry
gcloud artifacts docker images list \
  us-central1-docker.pkg.dev/YOUR_PROJECT_ID/ml-images

# Stream Cloud Logging for a Cloud Run service
gcloud logging read \
  "resource.type=cloud_run_revision AND resource.labels.service_name=YOUR_SERVICE" \
  --limit=50 \
  --format="table(timestamp,severity,textPayload)"

# Describe a Vertex AI custom training job
gcloud ai custom-jobs describe JOB_ID --region=us-central1

# List Cloud Run services
gcloud run services list --region=us-central1

# Get GKE credentials for kubectl
gcloud container clusters get-credentials YOUR_CLUSTER \
  --zone=us-central1-a \
  --project=YOUR_PROJECT_ID
```

---

## Contributing

1. Open an issue describing the proposed change.
2. Branch from `main`: `git checkout -b feat/my-change`.
3. Run `ruff check . && pytest tests/` before pushing.
4. Open a pull request — CI must pass before merge.
