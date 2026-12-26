import logging

import psycopg
from psycopg.rows import dict_row

log = logging.getLogger(__name__)


class InMemoryExpenseRepository:
    """Keeps expenses in this process only; they are lost on restart."""

    def __init__(self):
        self.expenses = []

    def add(self, expense_id, amount, category, expense_date):
        self.expenses.append(
            {"id": expense_id, "amount": amount, "category": category, "date": expense_date}
        )

    def list(self):
        """Newest date first, then by id."""
        return sorted(self.expenses, key=lambda e: (-e["date"].toordinal(), e["id"]))

    def healthy(self):
        return True


class PostgresExpenseRepository:
    """Stores expenses in PostgreSQL."""

    def __init__(self, database_url):
        self.database_url = database_url

    def add(self, expense_id, amount, category, expense_date):
        if not self.database_url:
            raise psycopg.OperationalError("DATABASE_URL is not configured.")
        with psycopg.connect(self.database_url) as connection:
            connection.execute(
                "INSERT INTO expenses (id, amount, category, date) VALUES (%s, %s, %s, %s)",
                (expense_id, amount, category, expense_date),
            )

    def list(self):
        """Newest date first, then by id."""
        with psycopg.connect(self.database_url, row_factory=dict_row) as connection:
            return connection.execute(
                "SELECT id, amount, category, date FROM expenses ORDER BY date DESC, id"
            ).fetchall()

    def healthy(self):
        try:
            with psycopg.connect(self.database_url, connect_timeout=2) as connection:
                connection.execute("SELECT 1")
            return True
        except psycopg.Error as error:
            # Only the error type: the message could contain connection details.
            log.warning("Database health check failed (%s).", type(error).__name__)
            return False
