# Outputs are printed after `apply` and can be queried with `terraform output`.
# They are the documented interface of this configuration.

output "container_id" {
  description = "Full ID of the running application container."
  value       = docker_container.app.id
}

output "container_name" {
  description = "Name of the running application container."
  value       = docker_container.app.name
}

output "app_url" {
  description = "URL to reach the application on the host."
  value       = "http://localhost:${var.host_port}"
}
