"""
app.py
======
Flask application for the Expense Tracker Web Application.

Routes
------
GET  /                  → Dashboard
GET  /add               → Add expense form
POST /add               → Process new expense
GET  /expenses          → View all expenses (with filters)
GET  /edit/<id>         → Edit form pre-filled
POST /edit/<id>         → Save updated expense
POST /delete/<id>       → Delete expense
GET  /reports           → Reports & download centre

Report Download Routes
----------------------
GET  /download/pdf/<period>   → Stream PDF report  (?year=&month=&week=)
GET  /download/csv/<period>   → Stream CSV report  (?year=&month=&week=)

JSON API (consumed by Chart.js via fetch)
-----------------------------------------
GET  /api/stats                 → KPI numbers
GET  /api/category-totals       → Pie / doughnut chart data
GET  /api/monthly-totals        → Bar / line chart data
GET  /api/monthly-category/<y>/<m> → Category totals for a month
GET  /api/report-preview        → Live preview stats for report download UI
"""

import os
import sys
import io
from datetime import date, datetime
from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, jsonify, abort, send_file, make_response,
)
from models import db, Expense, CATEGORIES
import report_utils

# ─────────────────────────────────────────────
#  App Factory
# ─────────────────────────────────────────────

def create_app() -> Flask:
    app = Flask(__name__)

    # Secret key for flash messages (change in production!)
    app.secret_key = os.environ.get("SECRET_KEY", "expense-tracker-dev-key-2024")

    # SQLite database stored next to app.py
    db_path = os.path.join(os.path.dirname(__file__), "expenses.db")
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # Initialise extensions
    db.init_app(app)

    # Create tables on first run
    with app.app_context():
        db.create_all()

    # Register all routes
    _register_routes(app)

    return app


# ─────────────────────────────────────────────
#  Input Validation Helper
# ─────────────────────────────────────────────

def _validate_expense(form: dict) -> tuple[dict | None, list[str]]:
    """
    Validate and coerce expense form data.

    Returns (cleaned_data, errors).
    cleaned_data is None if there are any errors.
    """
    errors = []

    # Amount
    try:
        amount = float(form.get("amount", "").strip())
        if amount <= 0:
            errors.append("Amount must be greater than zero.")
    except ValueError:
        amount = None
        errors.append("Please enter a valid amount.")

    # Category
    category = form.get("category", "").strip()
    if category not in CATEGORIES:
        errors.append(f"Invalid category selected.")

    # Description (optional)
    description = form.get("description", "").strip()

    # Date
    date_str = form.get("date", "").strip()
    try:
        expense_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        expense_date = None
        errors.append("Please enter a valid date (YYYY-MM-DD).")

    if errors:
        return None, errors

    return {
        "amount":      amount,
        "category":    category,
        "description": description,
        "date":        expense_date,
    }, []


# ─────────────────────────────────────────────
#  Route Registration
# ─────────────────────────────────────────────

def _register_routes(app: Flask) -> None:

    # ── Dashboard ────────────────────────────────────────────────
    @app.route("/")
    def dashboard():
        today       = date.today()
        total       = Expense.get_total()
        this_month  = Expense.get_total_for_month(today.year, today.month)
        top_cat     = Expense.get_top_category()
        count       = Expense.get_count()
        recent      = Expense.get_recent(5)
        cat_totals  = Expense.get_category_totals()

        return render_template(
            "dashboard.html",
            total=total,
            this_month=this_month,
            top_cat=top_cat,
            count=count,
            recent=recent,
            cat_totals=cat_totals,
            today=today,
        )

    # ── Add Expense ──────────────────────────────────────────────
    @app.route("/add", methods=["GET", "POST"])
    def add_expense():
        if request.method == "POST":
            data, errors = _validate_expense(request.form)
            if errors:
                for e in errors:
                    flash(e, "error")
                return render_template(
                    "add_expense.html",
                    categories=CATEGORIES,
                    form_data=request.form,
                )

            expense = Expense(
                amount=data["amount"],
                category=data["category"],
                description=data["description"],
                date=data["date"],
            )
            db.session.add(expense)
            db.session.commit()
            flash(
                f"Expense of ₹{data['amount']:,.2f} ({data['category']}) added successfully!",
                "success",
            )
            return redirect(url_for("dashboard"))

        return render_template(
            "add_expense.html",
            categories=CATEGORIES,
            form_data={},
            today=date.today().strftime("%Y-%m-%d"),
        )

    # ── View All Expenses ─────────────────────────────────────────
    @app.route("/expenses")
    def view_expenses():
        expenses = Expense.get_all()
        return render_template(
            "view_expenses.html",
            expenses=expenses,
            categories=CATEGORIES,
        )

    # ── Edit Expense ──────────────────────────────────────────────
    @app.route("/edit/<int:expense_id>", methods=["GET", "POST"])
    def edit_expense(expense_id: int):
        expense = Expense.get_by_id(expense_id)
        if not expense:
            flash("Expense not found.", "error")
            return redirect(url_for("view_expenses"))

        if request.method == "POST":
            data, errors = _validate_expense(request.form)
            if errors:
                for e in errors:
                    flash(e, "error")
                return render_template(
                    "edit_expense.html",
                    expense=expense,
                    categories=CATEGORIES,
                    form_data=request.form,
                )

            expense.amount      = data["amount"]
            expense.category    = data["category"]
            expense.description = data["description"]
            expense.date        = data["date"]
            db.session.commit()
            flash("Expense updated successfully!", "success")
            return redirect(url_for("view_expenses"))

        return render_template(
            "edit_expense.html",
            expense=expense,
            categories=CATEGORIES,
            form_data={},
        )

    # ── Delete Expense ────────────────────────────────────────────
    @app.route("/delete/<int:expense_id>", methods=["POST"])
    def delete_expense(expense_id: int):
        expense = Expense.get_by_id(expense_id)
        if not expense:
            flash("Expense not found.", "error")
            return redirect(url_for("view_expenses"))

        db.session.delete(expense)
        db.session.commit()
        flash(
            f"Expense #{expense_id} deleted successfully.",
            "success",
        )
        return redirect(url_for("view_expenses"))

    # ── Reports ───────────────────────────────────────────────────
    @app.route("/reports")
    def reports():
        today       = date.today()
        cat_totals  = Expense.get_category_totals()
        month_data  = Expense.get_monthly_totals()
        total       = Expense.get_total()
        count       = Expense.get_count()
        this_month  = Expense.get_total_for_month(today.year, today.month)
        top_cat     = Expense.get_top_category()

        # Build summary table: all months with total
        monthly_summary = []
        for row in month_data:
            y, m = row["month"].split("-")
            name = datetime(int(y), int(m), 1).strftime("%B %Y")
            monthly_summary.append({
                "label": name,
                "total": row["total"],
            })

        # Year range for the download panel dropdowns
        years = sorted({int(row["month"].split("-")[0]) for row in month_data}, reverse=True)
        if not years:
            years = [today.year]

        return render_template(
            "reports.html",
            cat_totals=cat_totals,
            monthly_summary=monthly_summary,
            total=total,
            count=count,
            this_month=this_month,
            top_cat=top_cat,
            today=today,
            years=years,
        )

    # ══════════════════════════════════════════════════════════════
    #  JSON API Endpoints (consumed by Chart.js via fetch)
    # ══════════════════════════════════════════════════════════════

    @app.route("/api/stats")
    def api_stats():
        """Return KPI summary numbers."""
        today = date.today()
        return jsonify({
            "total":      round(Expense.get_total(), 2),
            "this_month": round(Expense.get_total_for_month(today.year, today.month), 2),
            "top_cat":    Expense.get_top_category(),
            "count":      Expense.get_count(),
        })

    @app.route("/api/category-totals")
    def api_category_totals():
        """Return category labels and amounts for Chart.js."""
        totals = Expense.get_category_totals()
        return jsonify({
            "labels": list(totals.keys()),
            "data":   list(totals.values()),
        })

    @app.route("/api/monthly-totals")
    def api_monthly_totals():
        """Return month labels and totals for Chart.js bar/line chart."""
        rows = Expense.get_monthly_totals()
        labels, data = [], []
        for row in rows:
            y, m = row["month"].split("-")
            labels.append(datetime(int(y), int(m), 1).strftime("%b %Y"))
            data.append(row["total"])
        return jsonify({"labels": labels, "data": data})

    @app.route("/api/monthly-category/<int:year>/<int:month>")
    def api_monthly_category(year: int, month: int):
        """Return category breakdown for a specific month."""
        rows = (
            db.session.query(
                Expense.category,
                db.func.sum(Expense.amount).label("total"),
            )
            .filter(
                db.extract("year",  Expense.date) == year,
                db.extract("month", Expense.date) == month,
            )
            .group_by(Expense.category)
            .order_by(db.func.sum(Expense.amount).desc())
            .all()
        )
        return jsonify({
            "labels": [r.category for r in rows],
            "data":   [round(r.total, 2) for r in rows],
        })

    # ══════════════════════════════════════════════════════════════
    #  Report Download Endpoints
    # ══════════════════════════════════════════════════════════════

    @app.route("/download/pdf/<period>")
    def download_pdf(period: str):
        """
        Generate and stream a PDF report for the given period.
        Query params: year, month (for monthly), week (for weekly).
        """
        if period not in ("weekly", "monthly", "yearly"):
            abort(404)

        today = date.today()
        try:
            year  = int(request.args.get("year",  today.year))
            month = int(request.args.get("month", today.month))
            week  = int(request.args.get("week",  today.isocalendar()[1]))
        except (ValueError, TypeError):
            flash("Invalid report parameters.", "error")
            return redirect(url_for("reports"))

        data      = report_utils.get_report_data(period, year, month, week)
        pdf_bytes = report_utils.generate_pdf(data)

        safe_label = data["period_label"].replace(" ", "_").replace(",", "").replace("–", "-")
        filename   = f"expense_report_{period}_{safe_label}.pdf"
        return send_file(
            io.BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )

    @app.route("/download/csv/<period>")
    def download_csv(period: str):
        """
        Generate and stream a CSV report for the given period.
        Query params: year, month (for monthly), week (for weekly).
        """
        if period not in ("weekly", "monthly", "yearly"):
            abort(404)

        today = date.today()
        try:
            year  = int(request.args.get("year",  today.year))
            month = int(request.args.get("month", today.month))
            week  = int(request.args.get("week",  today.isocalendar()[1]))
        except (ValueError, TypeError):
            flash("Invalid report parameters.", "error")
            return redirect(url_for("reports"))

        data    = report_utils.get_report_data(period, year, month, week)
        csv_str = report_utils.generate_csv(data)

        safe_label = data["period_label"].replace(" ", "_").replace(",", "").replace("–", "-")
        filename   = f"expense_report_{period}_{safe_label}.csv"
        response   = make_response(csv_str)
        response.headers["Content-Disposition"] = f"attachment; filename={filename}"
        response.headers["Content-Type"]        = "text/csv; charset=utf-8"
        return response

    @app.route("/api/report-preview")
    def api_report_preview():
        """
        Return quick summary stats for the report download live-preview panel.
        Query params: period, year, month, week.
        """
        period = request.args.get("period", "monthly")
        if period not in ("weekly", "monthly", "yearly"):
            return jsonify({"error": "Invalid period"}), 400

        today = date.today()
        try:
            year  = int(request.args.get("year",  today.year))
            month = int(request.args.get("month", today.month))
            week  = int(request.args.get("week",  today.isocalendar()[1]))
        except (ValueError, TypeError):
            return jsonify({"error": "Invalid parameters"}), 400

        data = report_utils.get_report_data(period, year, month, week)
        return jsonify({
            "period_label":    data["period_label"],
            "total":           data["total"],
            "count":           data["count"],
            "avg":             data["avg"],
            "top_category":    data["top_category"],
            "category_totals": data["category_totals"],
        })

    # ── 404 handler ───────────────────────────────────────────────
    @app.errorhandler(404)
    def not_found(e):
        return render_template("404.html"), 404


# ─────────────────────────────────────────────
#  Entry Point
# ─────────────────────────────────────────────

app = create_app()

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
