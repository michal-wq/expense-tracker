# Architecture

Expense Tracker is one Flask application that stores expenses in PostgreSQL. The
same Docker image runs in every environment; only the configuration differs. The
diagrams follow the [C4 model](https://c4model.com/), levels 1 and 2.

## Level 1: context

Who uses the system, and which systems does it talk to?

```mermaid
graph TD
    user["User<br/>(person)"]
    system["Expense Tracker<br/>(software system)"]
    monitoring["Prometheus / Grafana<br/>(monitoring)"]

    user -->|"enters expenses in the browser or through the API"| system
    monitoring -->|"reads /metrics"| system
```

## Level 2: containers

Which separately running parts does it have? This is the full local setup:
Docker Compose with monitoring.

```mermaid
graph LR
    user["User"]
    operator["Operator"]

    subgraph app["Expense Tracker"]
        web["Web application<br/>Flask + Gunicorn, port 8000<br/>UI, REST API, /health, /ready, /metrics"]
        db[("PostgreSQL 16<br/>expenses")]
    end

    subgraph mon["Monitoring"]
        prom["Prometheus<br/>metrics and alerts"]
        grafana["Grafana<br/>dashboard"]
    end

    user -->|"HTTP"| web
    web -->|"SQL, DATABASE_URL"| db
    prom -->|"GET /metrics every 15 s"| web
    grafana -->|"PromQL"| prom
    operator -->|"HTTP"| grafana
```

## Environments

| Environment | App processes | Storage | Monitoring |
| --- | --- | --- | --- |
| Docker Compose | 1 container, 2 workers | PostgreSQL, named volume | no |
| Docker Compose with [monitoring](../MONITORING.md) | 1 container, 1 worker | PostgreSQL, named volume | yes |
| [Terraform](../terraform/README.md) (local Docker) | 1 container, 1 worker | in memory | no |
| [Kubernetes](../k8s/README.md) (kind) | 2 replicas, 1 worker each | PostgreSQL, persistent volume | no |
| [Render](../DEPLOYMENT.md) (production) | 1 instance, 1 worker | in memory | no |

**Render has no database.** Expenses entered there are lost on every restart,
idle spin-down, or redeploy. In-memory storage belongs to one process, so it only
works with a single worker.

## From commit to production

1. A pull request runs [CI](../.github/workflows/ci.yml): lint, tests with
   coverage gate, package check, Docker image tests, Trivy scan.
2. Changes are merged into `develop` and released with a pull request to `main`.
   Both branches require a green CI.
3. After green CI on `main`, [CD](../.github/workflows/cd.yml) calls the Render
   deploy hook.
4. Render builds the image. CD waits 90 seconds and runs a smoke test against
   the public URL.

## Technology decisions

| Topic | Choice | Reason |
| --- | --- | --- |
| Application | Python 3.12, Flask, Gunicorn | Small framework, enough for a few endpoints |
| Storage | PostgreSQL 16, in memory without `DATABASE_URL` | Shared by several replicas; still starts without a database ([ADR 0002](adr/0002-in-memory-fallback-storage.md)) |
| Deployment | Render through a deploy hook | A red CI never deploys ([ADR 0001](adr/0001-ci-gated-render-deployment.md)) |
| Infrastructure as code | Terraform with the Docker provider | Real Terraform workflow without cloud costs |
| Kubernetes | kind | Runs locally; shows replicas, probes, and rolling updates |
| Monitoring | Prometheus, Grafana | Read the existing `/metrics` endpoint; configuration is versioned |
| Image scan | Trivy in CI | Blocks fixable critical and high vulnerabilities |
