# Monitoring

Prometheus collects metrics from the local Docker Compose stack, and Grafana
shows them in a dashboard.

**Scope:** local Compose stack only. The Render and Kubernetes deployments are
not monitored. Alerts are only visible in Prometheus; nobody is notified.

## Start and stop

Run all commands from the project root:

```bash
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml up --build -d --wait
```

If port 5432 is already in use, run `export POSTGRES_PORT=5433` first.

| What | URL |
| --- | --- |
| Application | <http://localhost:8000> |
| Dashboard (read-only, no login) | <http://localhost:3000/d/expense-tracker-overview> |
| Prometheus targets | <http://localhost:9090/targets> |
| Prometheus alerts | <http://localhost:9090/alerts> |

Grafana can need a few more seconds after the command returns. To stop
everything and keep the expenses (the metrics history is deleted):

```bash
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml down
```

## Metrics

The application exposes them at `/metrics`. Prometheus reads them every 15 s
from `web:8000` ([configuration](monitoring/prometheus/prometheus.yml)).

| Metric | Type | Meaning |
| --- | --- | --- |
| `flask_http_request_total` | Counter | Requests by method and status |
| `flask_http_request_duration_seconds` | Histogram | Response time by method, status, and route |
| `expense_tracker_info` | Gauge | Application version |

**Check:** the target `expense-tracker` must be **UP** on the targets page, or
`"health":"up"` here:

```bash
curl -s http://localhost:9090/api/v1/targets | grep -o '"health":"[a-z]*"'
```

`web` runs with one Gunicorn worker in this setup, because each worker has its
own counters.

## Dashboard

"Expense Tracker Overview" is loaded automatically from
[its JSON file](monitoring/grafana/dashboards/expense-tracker-overview.json).
All values cover the last 5 minutes.

| Panel | Question | Normal (local test runs) | Act when |
| --- | --- | --- | --- |
| Request rate | Is the application used? | 0.8–1.7 req/s with test traffic; close to 0 when idle (only the container health check) | It drops to 0 or rises without a reason |
| Error rate (5xx) | Do requests fail because of us? | 0 % | Above 5 % |
| Latency p95 | Is the application fast enough? | 5–25 ms | Clearly above normal for several minutes, for example 500 ms |

```promql
# Request rate
sum(rate(flask_http_request_total[5m]))

# Error rate (5xx); "or vector(0)" shows 0 when there are no errors
(sum(rate(flask_http_request_total{status=~"5.."}[5m])) or vector(0)) / sum(rate(flask_http_request_total[5m]))

# Latency p95, estimated from the histogram buckets
histogram_quantile(0.95, sum by (le) (rate(flask_http_request_duration_seconds_bucket[5m])))
```

## Alerts

Defined in [alert.rules.yml](monitoring/prometheus/alert.rules.yml):

| Alert | Severity | Condition | Reason |
| --- | --- | --- | --- |
| `ExpenseTrackerDown` | critical | Target not reachable for 1 minute | Nobody can use the application. One minute ignores a short restart. |
| `HighErrorRate` | warning | More than 5 % 5xx **and** at least 5 errors in 5 minutes, for 5 minutes | Users notice failing requests. The minimum avoids alarms from a few errors with little traffic. |

Run the alert tests:

```bash
docker run --rm --entrypoint promtool -v "$PWD/monitoring/prometheus:/rules:ro" \
  -w /rules prom/prometheus:v3.17.0 test rules alert.tests.yml
```

## First steps when something is wrong

**`ExpenseTrackerDown`**

1. `docker compose ps -a`: is `web` running and healthy?
2. `docker compose logs --tail 50 web`: why did it stop?
3. Start both files again with the start command above.

**`HighErrorRate`**

1. `curl -i http://localhost:8000/ready`: 503 means the database is the cause,
   see below.
2. If it returns 200, look for the error in `docker compose logs --tail 50 web`.
3. If it started with a new version, go back to the previous one.

**`/ready` returns 503**

1. `docker compose ps -a db`: is `db` running and healthy?
2. `docker compose logs --tail 50 db`: why did it stop?
3. `docker compose start db`. The application reconnects without a restart.

## Create test traffic

Normal traffic for about 2 minutes:

```bash
for i in $(seq 240); do curl -s -o /dev/null http://localhost:8000/expenses; sleep 0.5; done
```

Errors for about 1 minute, by stopping the database:

```bash
docker compose stop db
for i in $(seq 120); do curl -s -o /dev/null http://localhost:8000/ready; sleep 0.5; done
docker compose start db
```

The dashboard shows the change after about 15 seconds.
