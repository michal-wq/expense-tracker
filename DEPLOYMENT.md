# Deployment runbook

Deploys the Expense Tracker to Render. A deploy starts automatically after a
merge to `main` once CI is green. Work through the numbered steps in order.

## 1. Environments

| Environment | Purpose | URL |
| --- | --- | --- |
| local | Development, PostgreSQL 16 via Docker Compose (`docker-compose.yml`) | http://127.0.0.1:8000 |
| terraform (local) | App container on local Docker, in-memory storage (`terraform/README.md`) | http://localhost:8000 |
| kubernetes (local) | 2 app replicas and PostgreSQL in kind (`k8s/README.md`) | http://localhost:30080 |
| Render | Production (free plan, Frankfurt) | `<RENDER_URL>` = full URL, e.g. `https://expense-tracker-xxxx.onrender.com` |

## 2. Prerequisites

Accounts:

- [ ] GitHub account with write access to `michal-wq/expense-tracker`
- [ ] Render account, connected to the GitHub account

Tools (only needed for local work), with check commands:

| Tool | Check | Needed |
| --- | --- | --- |
| Git | `git --version` | any recent version |
| uv | `uv --version` | 0.10.9 (as in CI) |
| Docker | `docker --version` | engine running |
| Make | `make --version` | any |

## 3. Local installation

```bash
git clone https://github.com/michal-wq/expense-tracker.git
cd expense-tracker
make install
docker compose up -d --wait db
DATABASE_URL='postgresql://expense_tracker:expense_tracker_local@127.0.0.1:5432/expense_tracker' make run
```

In a second terminal:

```bash
curl http://127.0.0.1:8000/health
```

Expected: `{"status": "ok", "version": "0.0.0-dev"}` (local dev server pretty-prints it).
Stop with `Ctrl+C`; `docker compose down` stops the database.
To run the app and database together in containers instead, use
`docker compose up --build` (see README, "Run with Docker").

## 4. Configuration

| Name | Default | Secret | Where set | Purpose |
| --- | --- | --- | --- | --- |
| `DATABASE_URL` | none | **yes** | Render environment (not set yet) | PostgreSQL connection URL. Without it, expenses are kept in memory and lost on restart. |
| `APP_VERSION` | `0.0.0-dev` | no | `render.yaml` | Version shown in `/health`. |
| `PORT` | none | no | `render.yaml` (`8000`) | Tells Render which port to route to. The container always listens on 8000. |
| `RENDER_DEPLOY_HOOK` | none | **yes** | GitHub secret | URL that triggers a Render deploy. |
| `APP_URL` | none | no | GitHub variable | Public URL used by the smoke test. |
| `POSTGRES_PASSWORD` | `expense_tracker_local` | **yes** | shell, local Compose only | Local database password. |

Never commit secrets. Secrets live in GitHub secrets or the Render environment.

## 5. First-time setup on Render

Do this once, after the release PR (`develop` → `main`) is merged, because Render
reads `render.yaml` from `main`.

1. Render dashboard → **New** → **Blueprint**.
2. Select the repository `michal-wq/expense-tracker`, branch `main`.
3. Render shows the service `expense-tracker` from `render.yaml`. Click **Apply**.
4. Wait until the first deploy shows **Live** (cold build takes several minutes).
5. Copy the service URL from the top of the service page. This is `<RENDER_URL>`.
6. Service → **Settings** → **Deploy Hook** → copy the URL.

## 6. GitHub secret and variable

Repository → **Settings** → **Secrets and variables** → **Actions**.

1. Tab **Secrets** → **New repository secret**: name `RENDER_DEPLOY_HOOK`, value = deploy hook URL from step 5.6.
2. Tab **Variables** → **New repository variable**: name `APP_URL`, value = `<RENDER_URL>`.

## 7. Deploy

Normal path (automatic):

1. Merge a PR into `main`.
2. GitHub → **Actions** → workflow **CI** runs on the push. Wait for green.
3. Workflow **CD** starts by itself after a green CI. It calls the deploy hook,
   waits 90 seconds, then runs `checks/smoke-test.sh`.
4. Render → service → **Events** shows the new deploy. Wait for **Live**.

Manual path (e.g. first test, or redeploy): GitHub → **Actions** → **CD** → **Run workflow** → branch `main`.

## 8. Verify

1. Health check:

   ```bash
   curl <RENDER_URL>/health
   ```

   Expected: `{"status":"ok","version":"1.0.0"}` with HTTP 200.
   The first call after idle can take 30–60 s (cold start).

2. Readiness check:

   ```bash
   curl <RENDER_URL>/ready
   ```

   Expected: `{"status":"ready"}` with HTTP 200 (Render runs with in-memory
   storage, so it is always ready).

3. Smoke test:

   ```bash
   checks/smoke-test.sh <RENDER_URL>
   ```

   Expected last line: `SMOKE TEST PASSED` (exit code 0).

4. CD log: GitHub → **Actions** → **CD** → step **Smoke-test the running service**
   ends with `SMOKE TEST PASSED`.
5. Render log: service → **Logs** shows Gunicorn access lines such as
   `GET /health HTTP/1.1" 200`.

## 9. Rollback

Use when a deploy is live but broken.

1. Render → service → **Events** → find the last good deploy → **Rollback**.
   Render redeploys that earlier build.
2. Verify with section 8 (`/health` returns 200 and the old `version`).
3. **Revert the bad commit on `main`** (PR from a `fix/` branch with `git revert <sha>`).
   Otherwise the next CD run deploys the broken code again.

If **Rollback** is not offered: trigger the deploy hook with the last good commit.

```bash
curl --request POST "<RENDER_DEPLOY_HOOK>&ref=<good-commit-sha>"
```

Limits:

- Rollback restores code only. Database data and schema are not rolled back.
- Rollback does not stop the next merge to `main` from deploying.

## 10. Troubleshooting

For metrics, alerts, and first steps in the local stack, see
[MONITORING.md](MONITORING.md).

| Symptom | Cause | Fix |
| --- | --- | --- |
| Smoke test or `curl` waits 30–60 s, then works | Cold start: free plan sleeps after ~15 min idle | Not an outage. Wait; the smoke test retries up to 12 times. |
| Render deploy fails on health check | `PORT` is not `8000`, so Render routes to the wrong port | Service → **Environment**: set `PORT=8000`, redeploy. |
| Render deploy fails, health check returns 404 | `healthCheckPath` is not `/health` | Service → **Settings** → **Health Check Path**: `/health`, redeploy. |
| CD step "Trigger Render deploy" fails | `RENDER_DEPLOY_HOOK` secret missing (`is not set`) or wrong key (HTTP 401) | Copy the hook URL again from Render and update the GitHub secret. |
| CD step "Smoke-test" fails: `APP_URL variable is not set` | Variable not created | Create variable `APP_URL` (section 6). |
| CD never starts after a merge | CI was red, or `cd.yml` is not on `main` yet | Fix CI and merge again; or run CD manually (section 7). |
| Expenses created on Render disappear | No `DATABASE_URL`: the app uses in-memory storage, which is cleared on restart, idle spin-down, or redeploy | Known limitation until a database is connected on Render. |
| Smoke test passes but old version is live | Build took longer than the 90 s wait | Check Render → **Events**; rerun the smoke test when the deploy is **Live**. |
| `/ready` returns 503 locally, `/health` returns 200 | The app cannot reach PostgreSQL | Check `docker compose ps`: `db` must be `healthy`; start it with `docker compose up -d --wait db`, and check `DATABASE_URL`. |
| Kubernetes pod shows `ErrImagePull` or `ImagePullBackOff` | The image is not loaded into kind | `kind load docker-image expense-tracker:local --name expense-tracker` |
| Kubernetes app pods stay at `READY 0/1` | `/ready` fails because PostgreSQL is not reachable | `kubectl -n expense-tracker get pods`: the `db` pod must be `1/1`. If it is not, check `kubectl -n expense-tracker logs deploy/db`. |

## 11. Contacts

This is a one-person project without a backup.

| Role | Contact |
| --- | --- |
| Service owner | [michal-wq](https://github.com/michal-wq) |
| Report a problem | [GitHub Issues](https://github.com/michal-wq/expense-tracker/issues) |
