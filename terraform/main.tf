# Infrastructure as Code for the Expense Tracker.
#
# Describes the application container on the LOCAL Docker daemon through the
# kreuzwerker/docker provider. No cloud account is required.
#
# Prerequisite - build the image once from the project root:
#   make docker-build

terraform {
  # Pin the Terraform CLI. Features used here work from 1.5 onwards.
  required_version = ">= 1.5.0"

  required_providers {
    docker = {
      source = "kreuzwerker/docker"
      # Pin the provider to major version 3: a future 4.x could rename
      # arguments and break `apply` without warning.
      version = "~> 3.0"
    }
  }
}

# The provider talks to the local Docker daemon over its default socket.
provider "docker" {}

# --- Image -------------------------------------------------------------------
# References the image built locally with `make docker-build`.
# keep_locally = true: `destroy` must not delete an image we built ourselves.
resource "docker_image" "app" {
  name         = "expense-tracker:${var.image_tag}"
  keep_locally = true
}

# --- Container ---------------------------------------------------------------
# The application container. Without DATABASE_URL the app uses in-memory
# storage; the image's HEALTHCHECK already probes /health.
resource "docker_container" "app" {
  name = var.container_name

  # Implicit dependency: referencing image_id makes Terraform create the image
  # resource first. No depends_on needed.
  image = docker_image.app.image_id

  # Publish container port 8000 on the host. host_port is validated (> 1024).
  ports {
    internal = 8000
    external = var.host_port
  }

  # Configuration comes from the environment. APP_VERSION shows up in /health.
  env = [
    "APP_VERSION=${var.app_version}",
  ]

  # Equivalent to `restart: unless-stopped` in Docker Compose.
  restart = "unless-stopped"
}
