import psycopg


class InMemoryExpenseRepository:
    """Keeps expenses in this process only; they are lost on restart."""

    def __init__(self):
        self.expenses = []

    def add(self, expense_id, amount, category, expense_date):
        self.expenses.append(
            {"id": expense_id, "amount": amount, "category": category, "date": expense_date}
        )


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
