import os

from flask import Flask
from prometheus_flask_exporter import PrometheusMetrics

from app.repository import InMemoryExpenseRepository, PostgresExpenseRepository
from app.routes import bp


def create_app(repository=None, registry=None) -> Flask:
    """Application factory.

    `registry` defaults to the global Prometheus registry. Tests pass a fresh
    one per app, otherwise the second create_app() call would try to register
    the same metric names twice.
    """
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

    # group_by="url_rule" labels requests with the route pattern, not the
    # concrete URL, so unknown or ID-containing URLs cannot create new series.
    metrics = PrometheusMetrics(app, registry=registry, group_by="url_rule")
    metrics.info("expense_tracker_info", "Application info", version=app.config["APP_VERSION"])
    return app
