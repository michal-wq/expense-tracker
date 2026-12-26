import os
from datetime import date
from decimal import Decimal
from uuid import UUID

import psycopg
import pytest
from prometheus_client import CollectorRegistry

from app import create_app
from app.repository import InMemoryExpenseRepository, PostgresExpenseRepository


@pytest.fixture
def test_database_url():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Run make test to start the test database.")
    return url


def make_client(repository):
    app = create_app(repository=repository, registry=CollectorRegistry())
    app.config.update(TESTING=True)
    return app.test_client()


@pytest.fixture
def memory_repository():
    return InMemoryExpenseRepository()


@pytest.fixture
def client(memory_repository):
    return make_client(memory_repository)


@pytest.fixture
def database_client(test_database_url):
    return make_client(PostgresExpenseRepository(test_database_url))


@pytest.fixture
def payload():
    return {
        "amount": "12.30",
        "category": "Groceries",
        "date": "2026-10-05",
    }


def test_expenses_schema_is_available(test_database_url):
    with psycopg.connect(test_database_url) as connection:
        result = connection.execute("SELECT to_regclass('public.expenses')::text").fetchone()

    assert result == ("expenses",)


def test_create_expense_returns_created_expense(database_client, payload, test_database_url):
    payload["amount"] = "123456789012345678901234567890.12"
    response = database_client.post("/api/expenses", json=payload)

    assert response.status_code == 201
    assert response.mimetype == "application/json"
    expense = response.get_json()
    expense_id = UUID(expense["id"])
    assert expense_id.version == 4
    assert str(expense_id) == expense["id"]
    assert expense == {"id": expense["id"], **payload}

    with psycopg.connect(test_database_url) as connection:
        row = connection.execute(
            "SELECT id, amount, category, date FROM expenses WHERE id = %s", (expense_id,)
        ).fetchone()
    assert row == (
        expense_id,
        Decimal(expense["amount"]),
        expense["category"],
        date.fromisoformat(expense["date"]),
    )


def test_create_expense_returns_internal_error_on_failed_insert(
    database_client, payload, test_database_url, monkeypatch
):
    created = database_client.post("/api/expenses", json=payload)
    assert created.status_code == 201
    expense_id = UUID(created.get_json()["id"])
    monkeypatch.setattr("app.routes.uuid4", lambda: expense_id)

    response = database_client.post("/api/expenses", json={**payload, "category": "Travel"})

    assert response.status_code == 500
    assert response.mimetype == "application/json"
    assert response.get_json() == {
        "error": {"code": "internal_error", "message": "The expense could not be saved."}
    }
    with psycopg.connect(test_database_url) as connection:
        rows = connection.execute(
            "SELECT category FROM expenses WHERE id = %s", (expense_id,)
        ).fetchall()
    assert rows == [(payload["category"],)]


def test_create_expense_stores_in_memory(client, memory_repository, payload):
    payload.update(amount="12.3", category="  Groceries  ")
    response = client.post("/api/expenses", json=payload)

    assert response.status_code == 201
    assert response.mimetype == "application/json"
    expense = response.get_json()
    assert expense == {
        "id": expense["id"],
        "amount": "12.30",
        "category": "Groceries",
        "date": "2026-10-05",
    }
    assert memory_repository.expenses == [
        {
            "id": UUID(expense["id"]),
            "amount": Decimal("12.30"),
            "category": "Groceries",
            "date": date(2026, 10, 5),
        }
    ]


def test_rejected_expense_is_not_stored_in_memory(client, memory_repository, payload):
    payload["amount"] = "0"
    response = client.post("/api/expenses", json=payload)

    assert response.status_code == 400
    assert memory_repository.expenses == []


@pytest.mark.parametrize(
    "database_url, repository_class",
    [
        ("postgresql://user:secret@localhost/db", PostgresExpenseRepository),
        ("", InMemoryExpenseRepository),
        (None, InMemoryExpenseRepository),
    ],
)
def test_create_app_selects_storage_from_database_url(monkeypatch, database_url, repository_class):
    if database_url is None:
        monkeypatch.delenv("DATABASE_URL", raising=False)
    else:
        monkeypatch.setenv("DATABASE_URL", database_url)

    app = create_app(registry=CollectorRegistry())

    assert type(app.extensions["expenses"]) is repository_class


@pytest.mark.parametrize("field", ["amount", "category", "date"])
def test_create_expense_rejects_missing_required_field(client, payload, field):
    del payload[field]
    response = client.post("/api/expenses", json=payload)

    assert response.status_code == 400
    assert response.mimetype == "application/json"
    assert response.get_json()["error"]["fields"] == {field: "This field is required."}


@pytest.mark.parametrize("amount", ["-12.30", "0", "0.00", "-0.00", "000.0"])
def test_create_expense_rejects_non_positive_amount(client, payload, amount):
    payload["amount"] = amount
    response = client.post("/api/expenses", json=payload)

    assert response.status_code == 400
    assert response.mimetype == "application/json"
    assert "amount" in response.get_json()["error"]["fields"]


@pytest.mark.parametrize(
    "amount, expected",
    [
        ("0.01", "0.01"),
        ("0012.3", "12.30"),
        ("12", "12.00"),
        ("123456789012345678901234567890.12", "123456789012345678901234567890.12"),
    ],
)
def test_create_expense_normalizes_exact_amount(database_client, payload, amount, expected):
    payload.update(amount=amount, category="  Groceries  ", date="2024-02-29")
    response = database_client.post("/api/expenses", json=payload)
    assert response.status_code == 201
    expense = response.get_json()
    assert expense == {
        "id": expense["id"],
        "amount": expected,
        "category": "Groceries",
        "date": "2024-02-29",
    }


@pytest.mark.parametrize(
    "field, value",
    [
        ("amount", None),
        ("amount", 12.30),
        ("amount", True),
        ("amount", []),
        ("amount", {}),
        ("amount", ""),
        ("amount", " 12.30 "),
        ("amount", "+12.30"),
        ("amount", ".50"),
        ("amount", "12."),
        ("amount", "12.345"),
        ("amount", "1e2"),
        ("amount", "12,30"),
        ("amount", "NaN"),
        ("amount", "Infinity"),
        ("amount", "１２.３０"),
        ("amount", "12\n"),
        ("category", None),
        ("category", 42),
        ("category", []),
        ("category", {}),
        ("category", ""),
        ("category", " \t\n"),
        ("date", None),
        ("date", 20261005),
        ("date", "2025-02-29"),
        ("date", "2026-04-31"),
        ("date", "2026-1-05"),
        ("date", "0000-01-01"),
        ("date", "2026-10-05T00:00:00"),
        ("date", " 2026-10-05"),
        ("date", "２０２６-10-05"),
        ("date", "2026-10-05\n"),
        ("id", "client-id"),
    ],
)
def test_create_expense_rejects_invalid_field(client, payload, field, value):
    payload[field] = value
    response = client.post("/api/expenses", json=payload)
    assert response.status_code == 400
    assert response.mimetype == "application/json"
    error = response.get_json()["error"]
    assert error["code"] == "validation_error"
    assert set(error["fields"]) == {field}


@pytest.mark.parametrize(
    "body, content_type",
    [
        ("", "application/json"),
        ("{", "application/json"),
        ("[]", "application/json"),
        ("null", "application/json"),
        ('"text"', "application/json"),
        ("42", "application/json"),
        ("true", "application/json"),
        ("{}", None),
        ("{}", "text/plain"),
        ("{}", "application/vnd.api+json"),
    ],
)
def test_create_expense_rejects_invalid_request(client, body, content_type):
    response = client.post("/api/expenses", data=body, content_type=content_type)
    assert response.status_code == 400
    assert response.mimetype == "application/json"
    assert response.get_json() == {
        "error": {
            "code": "invalid_request",
            "message": "Request must contain a JSON object with Content-Type application/json.",
        }
    }


def test_reports_all_field_errors(client):
    response = client.post("/api/expenses", json={"amount": "bad", "extra": True})
    assert response.status_code == 400
    fields = response.get_json()["error"]["fields"]
    assert set(fields) == {"amount", "category", "date", "extra"}
    assert fields["category"] == fields["date"] == "This field is required."
    assert fields["extra"] == "Unknown field."


def test_repeated_requests_generate_different_ids(database_client, payload):
    first_response = database_client.post("/api/expenses", json=payload)
    assert first_response.status_code == 201
    first = first_response.get_json()
    response = database_client.post(
        "/api/expenses",
        json=payload,
        content_type="application/json; charset=utf-8",
    )
    assert response.status_code == 201
    second = response.get_json()
    assert first["id"] != second["id"]


def test_list_expenses_is_empty_without_expenses(client):
    response = client.get("/api/expenses")

    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert response.get_json() == []


@pytest.mark.parametrize("client_fixture", ["client", "database_client"])
def test_list_expenses_returns_created_expenses_in_order(request, payload, client_fixture):
    client = request.getfixturevalue(client_fixture)
    created = [
        client.post("/api/expenses", json={**payload, "amount": "12.3", "date": day}).get_json()
        for day in ("2026-10-05", "2026-11-01", "2026-10-05", "2025-12-31")
    ]

    response = client.get("/api/expenses")

    assert response.status_code == 200
    # The test database is shared: ignore expenses from other tests.
    ids = {expense["id"] for expense in created}
    listed = [expense for expense in response.get_json() if expense["id"] in ids]
    same_day = sorted([created[0], created[2]], key=lambda expense: expense["id"])
    assert listed == [created[1], *same_day, created[3]]


def test_list_expenses_returns_internal_error_without_database():
    client = make_client(PostgresExpenseRepository("postgresql://user:secret@127.0.0.1:1/db"))

    response = client.get("/api/expenses")

    assert response.status_code == 500
    assert response.get_json() == {
        "error": {"code": "internal_error", "message": "The expenses could not be loaded."}
    }


@pytest.mark.parametrize("client_fixture", ["client", "database_client"])
def test_summary_returns_exact_totals_for_month(request, client_fixture):
    client = request.getfixturevalue(client_fixture)
    # A month no other test uses, because the test database is shared.
    for amount, category, day in [
        ("0.10", "Travel", "1904-02-01"),
        ("0.20", "Travel", "1904-02-29"),
        ("12.3", "Groceries", "1904-02-10"),
        ("50", "Groceries", "1904-01-31"),
        ("60", "Groceries", "1904-03-01"),
    ]:
        body = {"amount": amount, "category": category, "date": day}
        assert client.post("/api/expenses", json=body).status_code == 201

    response = client.get("/api/summary?month=1904-02")

    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert response.get_json() == {
        "month": "1904-02",
        "total": "12.60",
        "categories": [
            {"category": "Groceries", "total": "12.30"},
            {"category": "Travel", "total": "0.30"},
        ],
    }


def test_summary_without_month_counts_all_expenses(client, payload):
    # More than 28 digits: checks that the sum is not rounded.
    payload["amount"] = "123456789012345678901234567890.12"
    client.post("/api/expenses", json=payload)
    client.post("/api/expenses", json={**payload, "amount": "0.01", "date": "2025-01-01"})

    assert client.get("/api/summary").get_json() == {
        "month": None,
        "total": "123456789012345678901234567890.13",
        "categories": [
            {"category": "Groceries", "total": "123456789012345678901234567890.13"},
        ],
    }


def test_summary_without_matches_is_zero(client, payload):
    client.post("/api/expenses", json=payload)

    response = client.get("/api/summary?month=2026-09")

    assert response.status_code == 200
    assert response.get_json() == {"month": "2026-09", "total": "0.00", "categories": []}


@pytest.mark.parametrize("month", ["2026-13", "2026-00", "0000-01", "2026-1", "abc", ""])
def test_summary_rejects_invalid_month(client, month):
    response = client.get("/api/summary", query_string={"month": month})

    assert response.status_code == 400
    error = response.get_json()["error"]
    assert error["code"] == "validation_error"
    assert set(error["fields"]) == {"month"}


def test_summary_returns_internal_error_without_database():
    client = make_client(PostgresExpenseRepository("postgresql://user:secret@127.0.0.1:1/db"))

    response = client.get("/api/summary")

    assert response.status_code == 500
    assert response.get_json() == {
        "error": {"code": "internal_error", "message": "The expenses could not be loaded."}
    }


def test_status_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.get_json() == {"name": "expense-tracker", "status": "running"}


def test_health_endpoint_returns_default_version(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "version": "0.0.0-dev"}


def test_health_endpoint_returns_configured_version(monkeypatch):
    monkeypatch.setenv("APP_VERSION", "1.2.3")
    response = create_app(registry=CollectorRegistry()).test_client().get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "version": "1.2.3"}


def test_expenses_page_endpoint_returns_html(client):
    response = client.get("/expenses")

    assert response.status_code == 200
    assert response.mimetype == "text/html"
    assert "<h1>Expense Tracker</h1>" in response.get_data(as_text=True)


def test_ready_reports_ready_with_in_memory_repository(client):
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ready"}


def test_ready_returns_503_when_storage_is_unavailable():
    class BrokenRepository:
        def healthy(self):
            return False

    response = make_client(BrokenRepository()).get("/ready")

    assert response.status_code == 503
    assert response.get_json() == {"status": "unavailable"}


def test_postgres_repository_is_healthy_with_reachable_database(test_database_url):
    assert PostgresExpenseRepository(test_database_url).healthy() is True


def test_postgres_repository_is_unhealthy_without_reachable_database():
    repository = PostgresExpenseRepository("postgresql://user:secret@127.0.0.1:1/db")

    assert repository.healthy() is False


def test_metrics_endpoint_exposes_app_info(client):
    response = client.get("/metrics")

    assert response.status_code == 200
    assert response.mimetype == "text/plain"
    assert "expense_tracker_info" in response.get_data(as_text=True)


def test_metrics_count_requests_by_status_and_route(client, payload):
    assert client.post("/api/expenses", json=payload).status_code == 201

    metrics = client.get("/metrics").get_data(as_text=True)

    assert 'flask_http_request_total{method="POST",status="201"} 1.0' in metrics
    assert any(
        line.startswith("flask_http_request_duration_seconds_count{")
        and 'url_rule="/api/expenses"' in line
        and 'status="201"' in line
        for line in metrics.splitlines()
    )


def test_metrics_do_not_use_unknown_urls_as_labels(client):
    assert client.get("/does-not-exist-123").status_code == 404

    assert "/does-not-exist-123" not in client.get("/metrics").get_data(as_text=True)
