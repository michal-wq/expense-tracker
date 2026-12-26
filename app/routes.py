import re
from datetime import date
from decimal import MAX_PREC, Decimal, localcontext
from uuid import uuid4

import psycopg
from flask import Blueprint, current_app, jsonify, render_template, request

bp = Blueprint("main", __name__)


@bp.get("/")
def index():
    return jsonify(
        name="expense-tracker",
        status="running",
    )


@bp.get("/health")
def health():
    return jsonify(status="ok", version=current_app.config["APP_VERSION"])


@bp.get("/ready")
def ready():
    """Readiness: can this instance serve traffic? Checks dependencies."""
    if current_app.extensions["expenses"].healthy():
        return jsonify(status="ready")
    return jsonify(status="unavailable"), 503


@bp.get("/expenses")
def expenses_page():
    return render_template("index.html")


def validate_expense(payload):
    """Collect field errors without changing the request data."""
    required = {"amount", "category", "date"}
    errors = {}
    for field in required:
        if field not in payload:
            errors[field] = "This field is required."
    for field in payload:
        if field not in required:
            errors[field] = "Unknown field."

    if "amount" in payload:
        amount = payload["amount"]
        if not isinstance(amount, str) or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]{1,2})?", amount):
            errors["amount"] = "Must be a decimal string with at most two decimal places."
        elif Decimal(amount) <= 0:
            errors["amount"] = "Must be greater than zero."

    if "category" in payload:
        category = payload["category"]
        if not isinstance(category, str) or not category.strip():
            errors["category"] = "Must be a non-empty string."

    if "date" in payload:
        expense_date = payload["date"]
        if not isinstance(expense_date, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}", expense_date
        ):
            errors["date"] = "Must be a valid YYYY-MM-DD date."
        else:
            try:
                date.fromisoformat(expense_date)
            except ValueError:
                errors["date"] = "Must be a valid YYYY-MM-DD date."
    return errors


def expense_json(expense):
    """The one JSON format for an expense in all responses."""
    return {
        "id": str(expense["id"]),
        "amount": format(expense["amount"], ".2f"),
        "category": expense["category"],
        "date": expense["date"].isoformat(),
    }


def load_error(error):
    current_app.logger.error("Could not load expenses (%s).", type(error).__name__)
    return jsonify(
        error={"code": "internal_error", "message": "The expenses could not be loaded."},
    ), 500


@bp.get("/api/expenses")
def list_expenses():
    try:
        expenses = current_app.extensions["expenses"].list()
    except psycopg.Error as error:
        return load_error(error)
    return jsonify([expense_json(expense) for expense in expenses])


def is_valid_month(month):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", month):
        return False
    try:
        date.fromisoformat(f"{month}-01")
    except ValueError:
        return False
    return True


@bp.get("/api/summary")
def summary():
    """Total and totals per category, for one month or for all expenses."""
    month = request.args.get("month")
    if month is not None and not is_valid_month(month):
        return jsonify(
            error={
                "code": "validation_error",
                "message": "Request validation failed.",
                "fields": {"month": "Must be a valid YYYY-MM month."},
            }
        ), 400

    try:
        expenses = current_app.extensions["expenses"].list()
    except psycopg.Error as error:
        return load_error(error)

    totals = {}
    # Decimal rounds sums to 28 digits by default; amounts have no upper limit.
    with localcontext(prec=MAX_PREC):
        for expense in expenses:
            if month is None or expense["date"].isoformat().startswith(month):
                category = expense["category"]
                totals[category] = totals.get(category, Decimal(0)) + expense["amount"]
        total = sum(totals.values(), Decimal(0))

    return jsonify(
        month=month,
        total=format(total, ".2f"),
        categories=[
            {"category": category, "total": format(totals[category], ".2f")}
            for category in sorted(totals)
        ],
    )


@bp.post("/api/expenses")
def create_expense():
    payload = None
    if request.mimetype == "application/json":
        payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(
            error={
                "code": "invalid_request",
                "message": "Request must contain a JSON object with Content-Type application/json.",
            }
        ), 400

    errors = validate_expense(payload)
    if errors:
        return jsonify(
            error={
                "code": "validation_error",
                "message": "Request validation failed.",
                "fields": errors,
            }
        ), 400

    amount = Decimal(payload["amount"])
    expense_id = uuid4()
    category = payload["category"].strip()
    expense_date = date.fromisoformat(payload["date"])

    try:
        current_app.extensions["expenses"].add(expense_id, amount, category, expense_date)
    except psycopg.Error as error:
        current_app.logger.error("Could not save expense (%s).", type(error).__name__)
        return jsonify(
            error={"code": "internal_error", "message": "The expense could not be saved."},
        ), 500

    expense = {"id": expense_id, "amount": amount, "category": category, "date": expense_date}
    return jsonify(expense_json(expense)), 201
