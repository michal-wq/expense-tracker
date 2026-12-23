# Terraform: Expense Tracker on local Docker

Describes the application container declaratively with the `kreuzwerker/docker`
provider. Everything runs on the **local** Docker daemon; no cloud account is
needed. The app runs without a database here and keeps expenses in memory. For
the app with PostgreSQL, use Docker Compose (see the [project README](../README.md)).

## Files

| File | Content |
| --- | --- |
| `main.tf` | Terraform and provider versions, `docker_image`, `docker_container` |
| `variables.tf` | Input variables with descriptions and validation |
| `outputs.tf` | Values printed after `apply` |
| `terraform.tfvars.example` | Template for your own values |
| `.terraform.lock.hcl` | Exact provider version and checksums (committed) |

## Prerequisites

- Terraform 1.5 or newer and a running Docker engine
- The image `expense-tracker:local`, built from the project root:

  ```bash
  make docker-build
  ```

  Without it, the provider tries to pull the image from a registry and fails.

## Variables

| Name | Type | Default | Description |
| --- | --- | --- | --- |
| `container_name` | string | `expense-tracker-tf` | Name of the application container |
| `host_port` | number | `8000` | Host port mapped to container port 8000; must be 1025–65535 |
| `image_tag` | string | `local` | Tag of the local image `expense-tracker:<image_tag>` |
| `app_version` | string | `1.0.0-iac` | `APP_VERSION` in the container, shown by `/health` |

To override values, copy `terraform.tfvars.example` to `terraform.tfvars` and
edit it, or pass a flag such as `-var="host_port=8081"`.

## Outputs

| Name | Description |
| --- | --- |
| `app_url` | URL of the application on the host |
| `container_name` | Name of the running container |
| `container_id` | Full ID of the running container |

## Usage

Run these commands in `terraform/`. Port 8000 must be free, so stop the Compose
stack first or choose another `host_port`.

```bash
terraform init
terraform fmt -check
terraform validate
terraform plan       # Plan: 2 to add, 0 to change, 0 to destroy.
terraform apply      # confirm with yes
curl http://localhost:8000/health
# {"status":"ok","version":"1.0.0-iac"}
```

The configuration is idempotent. A second `terraform plan` after `apply` reports:

```text
No changes. Your infrastructure matches the configuration.
```

Remove the container again:

```bash
terraform destroy    # confirm with yes
```

The image stays available because of `keep_locally = true`.

## State

Terraform stores its state locally in `terraform.tfstate`. State can contain
secrets in plain text, so the root `.gitignore` excludes state files,
`.terraform/` and `*.tfvars`.
