import os

from flask import Flask

from app.repository import InMemoryExpenseRepository, PostgresExpenseRepository
from app.routes import bp


def create_app(repository=None) -> Flask:
    app = Flask(__name__)
    app.config["APP_VERSION"] = os.environ.get("APP_VERSION", "0.0.0-dev")
    if repository is None:
        database_url = os.environ.get("DATABASE_URL")
        if database_url:
            repository = PostgresExpenseRepository(database_url)
        else:
            repository = InMemoryExpenseRepository()
    app.extensions["expenses"] = repository
    app.register_blueprint(bp)
    return app
