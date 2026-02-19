variable "project_id" {
  description = "The GCP project ID that owns all resources created by this module."
  type        = string
}

variable "region" {
  description = "GCP region for all regional resources (Artifact Registry, Cloud Run, etc.)."
  type        = string
  default     = "us-central1"
}

variable "project_slug" {
  description = "Short, lowercase, hyphen-separated name used as a resource name prefix."
  type        = string
}

variable "gcs_bucket_name" {
  description = <<-EOT
    Name of the GCS bucket to create. Must be globally unique.
    Defaults to '<project_id>-<project_slug>-artifacts'.
  EOT
  type        = string
  default     = ""
}

variable "gcs_location" {
  description = "GCS bucket location. Use a multi-region (US, EU, ASIA) for HA or a region to match compute."
  type        = string
  default     = "US"
}

variable "gcs_storage_class" {
  description = "GCS storage class: STANDARD, NEARLINE, COLDLINE, or ARCHIVE."
  type        = string
  default     = "STANDARD"
}

variable "artifact_registry_repo_id" {
  description = "Artifact Registry repository ID. Defaults to '<project_slug>-images'."
  type        = string
  default     = ""
}

variable "artifact_registry_format" {
  description = "Artifact Registry repository format. DOCKER is used for container images."
  type        = string
  default     = "DOCKER"
}

variable "artifact_registry_description" {
  description = "Human-readable description for the Artifact Registry repository."
  type        = string
  default     = "Container images for ML microservices"
}

variable "enable_versioning" {
  description = "Enable object versioning on the GCS bucket to support model artefact rollbacks."
  type        = bool
  default     = true
}

variable "labels" {
  description = "Map of labels to apply to all resources."
  type        = map(string)
  default = {
    managed-by  = "terraform"
    environment = "production"
  }
}
