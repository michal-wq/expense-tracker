# 0001 – Deploy to Render only through a deploy hook after green CI

## Status

accepted (2026-12-08)

## Context

The app must be deployed automatically to Render (free plan) after a merge to
`main`, and a broken build must never reach production. Render can deploy in
three ways:

- **Auto-deploy on every commit:** Render deploys each push to `main` by itself.
  This is the simplest setup, but Render does not know whether CI passed, so a
  red commit is deployed anyway.
- **Auto-deploy with `checksPass`:** Render waits for the GitHub checks of the
  commit before deploying. This keeps the gate, but the deploy is controlled in
  Render's settings and not visible in our workflows.
- **Deploy hook called from GitHub Actions:** a secret URL that starts a deploy.
  The pipeline decides when to call it.

The free plan also has limits: instances sleep after about 15 minutes without
traffic, and the free PostgreSQL database expires about one month after
creation, which would be around the project deadline.

## Decision

We turn Render's auto-deploy off (`autoDeployTrigger: off` in `render.yaml`).
`.github/workflows/cd.yml` calls the Render deploy hook only after the CI
workflow succeeded on a push to `main`, waits 90 seconds, and then runs
`checks/smoke-test.sh` against the live URL. The hook URL is stored as the
GitHub secret `RENDER_DEPLOY_HOOK`.

We do not connect a database on Render for now.

## Consequences

Positive:

- A red CI run never deploys. The whole path (CI, deploy, smoke test) is visible
  in GitHub Actions and versioned in the repository.
- The smoke test shows a failed deploy as a red CD run.
- No dependency on how Render evaluates GitHub checks.

Negative:

- Cold starts: after idle time the first request takes 30–60 seconds. The smoke
  test retries `/health` for this reason; users will notice it.
- No database on Render: valid `POST /api/expenses` requests return 500 there.
  The smoke test only checks that an invalid request returns 400. This stays
  until the in-memory fallback or a paid database exists.
- The smoke test checks that a healthy service is live, but not which commit is
  live. After the fixed 90 second wait it can test the previous version if the
  build is still running.
- The deploy hook is a secret that anyone could use to trigger a deploy. If it
  leaks, it must be regenerated in Render and updated in GitHub.
- A rollback in Render is undone by the next CD run unless the bad commit is
  reverted on `main` first (see `DEPLOYMENT.md`).
