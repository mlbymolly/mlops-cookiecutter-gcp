terraform {
  required_version = ">= 1.7"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }

  # ── Remote state ─────────────────────────────────────────────────────────
  # Uncomment and populate after the GCS bucket exists (bootstrap order).
  # backend "gcs" {
  #   bucket = "<your-tfstate-bucket>"
  #   prefix = "{{ cookiecutter.project_slug }}/terraform/state"
  # }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

# ── Local values ──────────────────────────────────────────────────────────────

locals {
  bucket_name = (
    var.gcs_bucket_name != ""
    ? var.gcs_bucket_name
    : "${var.project_id}-${var.project_slug}-artifacts"
  )

  ar_repo_id = (
    var.artifact_registry_repo_id != ""
    ? var.artifact_registry_repo_id
    : "${var.project_slug}-images"
  )
}

# ── Enable required APIs ───────────────────────────────────────────────────────

resource "google_project_service" "apis" {
  for_each = toset([
    "storage.googleapis.com",
    "artifactregistry.googleapis.com",
    "run.googleapis.com",
    "container.googleapis.com",
    "aiplatform.googleapis.com",
    "secretmanager.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com",
    "cloudbuild.googleapis.com",
  ])

  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

# ── GCS Bucket ────────────────────────────────────────────────────────────────

resource "google_storage_bucket" "artifacts" {
  name          = local.bucket_name
  project       = var.project_id
  location      = var.gcs_location
  storage_class = var.gcs_storage_class
  labels        = var.labels

  # Prevent accidental deletion of model artefacts
  force_destroy = false

  uniform_bucket_level_access = true

  versioning {
    enabled = var.enable_versioning
  }

  lifecycle_rule {
    condition {
      age                = 365
      num_newer_versions = 5
    }
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
  }

  lifecycle_rule {
    condition {
      age                = 730
      num_newer_versions = 5
    }
    action {
      type          = "SetStorageClass"
      storage_class = "COLDLINE"
    }
  }

  depends_on = [google_project_service.apis]
}

# ── Artifact Registry — Docker repository ─────────────────────────────────────

resource "google_artifact_registry_repository" "ml_images" {
  project       = var.project_id
  location      = var.region
  repository_id = local.ar_repo_id
  description   = var.artifact_registry_description
  format        = var.artifact_registry_format
  labels        = var.labels

  # Enable vulnerability scanning for all pushed images
  docker_config {
    immutable_tags = false
  }

  cleanup_policies {
    id     = "keep-last-10-releases"
    action = "KEEP"
    most_recent_versions {
      keep_count = 10
    }
  }

  cleanup_policies {
    id     = "delete-untagged-after-7d"
    action = "DELETE"
    condition {
      tag_state  = "UNTAGGED"
      older_than = "604800s"  # 7 days
    }
  }

  depends_on = [google_project_service.apis]
}

# ── IAM — Cloud Build can push images ─────────────────────────────────────────

data "google_project" "project" {
  project_id = var.project_id
}

resource "google_artifact_registry_repository_iam_member" "cloudbuild_writer" {
  project    = var.project_id
  location   = var.region
  repository = google_artifact_registry_repository.ml_images.name
  role       = "roles/artifactregistry.writer"
  member     = "serviceAccount:${data.google_project.project.number}@cloudbuild.gserviceaccount.com"
}

# ── IAM — Workload identity SA for the application ────────────────────────────

resource "google_service_account" "app_sa" {
  project      = var.project_id
  account_id   = "${var.project_slug}-app-sa"
  display_name = "${var.project_slug} application service account"
}

resource "google_storage_bucket_iam_member" "app_sa_gcs" {
  bucket = google_storage_bucket.artifacts.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.app_sa.email}"
}

resource "google_project_iam_member" "app_sa_logging" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.app_sa.email}"
}

resource "google_project_iam_member" "app_sa_monitoring" {
  project = var.project_id
  role    = "roles/monitoring.metricWriter"
  member  = "serviceAccount:${google_service_account.app_sa.email}"
}

# ── Outputs ───────────────────────────────────────────────────────────────────

output "gcs_bucket_name" {
  description = "Name of the GCS artefacts bucket."
  value       = google_storage_bucket.artifacts.name
}

output "gcs_bucket_url" {
  description = "GCS URI of the artefacts bucket."
  value       = "gs://${google_storage_bucket.artifacts.name}"
}

output "artifact_registry_url" {
  description = "Artifact Registry repository URL (use as Docker registry prefix)."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.ml_images.repository_id}"
}

output "app_service_account_email" {
  description = "Email of the application Google Service Account."
  value       = google_service_account.app_sa.email
}
