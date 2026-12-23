# 0002 – Fall back to in-memory storage without DATABASE_URL

## Status

accepted (2026-12-23)

## Context

The course requires the app to run without a database: with `DATABASE_URL` it
uses PostgreSQL, without it it keeps data in memory. Until now the route opened
a PostgreSQL connection itself, so without `DATABASE_URL` every valid
`POST /api/expenses` returned 500. That is the case on Render, where no database
is connected (see ADR 0001). Tests for request handling also needed a database
only because storage was built into the route.

Options considered:

- **Always require PostgreSQL:** one storage path, but the app is not usable
  without a database, on Render or in a quick local run.
- **SQLite as the fallback:** survives restarts in one container, but adds a
  second SQL dialect and schema to maintain, and Render's free plan has no
  persistent disk, so data would still be lost on redeploy.
- **Render free PostgreSQL:** real persistence on Render, but the free database
  expires about one month after creation, around the project deadline.
- **Small storage classes chosen at startup:** routes call one `add` method; a
  PostgreSQL class or an in-memory class sits behind it.

## Decision

We add `app/repository.py` with two classes that have the same method,
`add(expense_id, amount, category, expense_date)`:

- `PostgresExpenseRepository` runs the existing `INSERT` with one connection per
  call.
- `InMemoryExpenseRepository` appends the expense to a Python list.

`create_app()` uses PostgreSQL when `DATABASE_URL` is set and not empty, and the
in-memory class otherwise. Tests can pass a repository to `create_app()`
directly. The route gets the repository from `app.extensions["expenses"]`.

## Consequences

Positive:

- The app works without a database: valid expenses return 201 locally and on
  Render instead of 500.
- Validation and response tests run against the in-memory class; only the
  PostgreSQL tests need the test database.
- The route no longer opens database connections or contains SQL.
- The list, delete, and summary endpoints can add their methods to both classes.

Negative:

- In-memory data is lost on every restart, and on Render also on idle spin-down
  and redeploy.
- Each process has its own list. This is only consistent with one Gunicorn
  worker, which is the current default in the Dockerfile. More workers would
  each show different data.
- Every new storage method must be written twice and kept consistent.
- The route still catches `psycopg.Error` to return 500, so it still imports
  psycopg. The in-memory class never raises it.
