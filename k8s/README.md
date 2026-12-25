# Kubernetes: Expense Tracker in kind

Runs two application replicas and one PostgreSQL in a local
[kind](https://kind.sigs.k8s.io/) cluster.

## Files

| File | Content |
| --- | --- |
| `kind/cluster.yaml` | kind cluster with port 30080 open on localhost (not a manifest) |
| `00-namespace.yaml` | Namespace `expense-tracker` |
| `postgres.yaml` | PostgreSQL 16 with a persistent volume, Service `db` |
| `deployment.yaml` | Application: 2 replicas, probes, resource limits, rolling update |
| `service.yaml` | Service port 80 → container port 8000, NodePort 30080 |

## Setup

You need a running Docker engine, `kind`, and `kubectl`. Run all commands from
the project root.

1. Create the cluster and load the image. kind cannot see local images on its own.

   ```bash
   kind create cluster --config k8s/kind/cluster.yaml
   make docker-build
   kind load docker-image expense-tracker:local --name expense-tracker
   ```

2. Create the database Secret and the schema, once per cluster:

   ```bash
   kubectl apply -f k8s/00-namespace.yaml
   DB_PASSWORD=$(openssl rand -hex 16)
   kubectl -n expense-tracker create secret generic expense-tracker-db \
     --from-literal=POSTGRES_PASSWORD="$DB_PASSWORD" \
     --from-literal=DATABASE_URL="postgresql://expense_tracker:$DB_PASSWORD@db:5432/expense_tracker"
   kubectl -n expense-tracker create configmap db-init --from-file=init.sql=db/init.sql
   ```

   The password is random and exists only in the cluster; never commit it. Do
   not recreate the Secret later: PostgreSQL keeps the password from its first
   start in the volume, so a new one would not match.

3. Deploy:

   ```bash
   kubectl apply -f k8s/
   kubectl -n expense-tracker rollout status deployment/db
   kubectl -n expense-tracker rollout status deployment/expense-tracker
   ```

## Check

```bash
kubectl -n expense-tracker get pods     # 3 pods, all READY 1/1
curl http://localhost:30080/health
curl http://localhost:30080/ready
curl -i http://localhost:30080/api/expenses \
  -H 'Content-Type: application/json' \
  -d '{"amount":"12.30","category":"Groceries","date":"2026-10-05"}'
kubectl -n expense-tracker exec deploy/db -- \
  psql -U expense_tracker -d expense_tracker -c "SELECT * FROM expenses;"
```

The UI is at <http://localhost:30080/expenses>.

## Probes

- **Liveness, `/health`:** does not check the database. If it fails, Kubernetes
  restarts the container. Restarting the app would not repair a database outage.
- **Readiness, `/ready`:** checks the database. If it fails, the pod stays
  running but gets no traffic. While the database is down, no pod is ready and
  the Service does not answer, not even on `/health`.

## Rolling update and rollback

Build a second image with a different version and roll it out:

```bash
printf 'FROM expense-tracker:local\nENV APP_VERSION=2.0.0\n' | docker build -t expense-tracker:v2 -
kind load docker-image expense-tracker:v2 --name expense-tracker
kubectl -n expense-tracker set image deployment/expense-tracker expense-tracker=expense-tracker:v2
kubectl -n expense-tracker rollout status deployment/expense-tracker
sleep 10                                # old pods still answer for a few seconds
curl http://localhost:30080/health      # version 2.0.0
```

Go back to the previous version:

```bash
kubectl -n expense-tracker rollout undo deployment/expense-tracker
kubectl -n expense-tracker rollout status deployment/expense-tracker
```

Three settings prevent lost requests: `maxUnavailable: 0` keeps two pods
available, the readiness probe holds traffic back until a new pod is ready, and
the `preStop` sleep lets an old pod keep answering until the Service has stopped
using it. The [test log](../docs/evidence/kubernetes-rollout.txt) shows 4 failed
requests without `preStop` and 0 of 108 with it.

## Cleanup

This deletes the cluster and all expenses stored in it:

```bash
kind delete cluster --name expense-tracker
```
