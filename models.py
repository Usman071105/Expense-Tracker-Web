
from datetime import date, datetime
from flask_sqlalchemy import SQLAlchemy

# Shared db instance — imported by app.py
db = SQLAlchemy()

# Valid expense categories (single source of truth)
CATEGORIES = [
    "Food", "Travel", "Shopping", "Bills",
    "Entertainment", "Health", "Education", "Others"
]


class Expense(db.Model):
    """
    Represents a single expense record.

    Attributes
    ----------
    id          : Auto-incremented primary key.
    amount      : Positive monetary value (float).
    category    : One of the predefined CATEGORIES.
    description : Optional short description of the expense.
    date        : The date the expense was incurred.
    """

    __tablename__ = "expenses"

    id          = db.Column(db.Integer, primary_key=True)
    amount      = db.Column(db.Float,   nullable=False)
    category    = db.Column(db.String(50),  nullable=False)
    description = db.Column(db.String(200), nullable=True, default="")
    date        = db.Column(db.Date,    nullable=False, default=date.today)

    # ─────────────────────────────────────────────
    #  Representation
    # ─────────────────────────────────────────────

    def __repr__(self) -> str:
        return f"<Expense #{self.id} {self.category} ₹{self.amount:.2f}>"

    def to_dict(self) -> dict:
        """Serialise the record to a JSON-safe dict."""
        return {
            "id":          self.id,
            "amount":      self.amount,
            "category":    self.category,
            "description": self.description or "",
            "date":        self.date.strftime("%Y-%m-%d"),
        }

    # ─────────────────────────────────────────────
    #  Class-level Query Helpers
    # ─────────────────────────────────────────────

    @classmethod
    def get_all(cls) -> list["Expense"]:
        """Return all expenses ordered by date descending."""
        return cls.query.order_by(cls.date.desc()).all()

    @classmethod
    def get_by_id(cls, expense_id: int) -> "Expense | None":
        """Return a single expense or None."""
        return cls.query.get(expense_id)

    @classmethod
    def get_total(cls) -> float:
        """Return the sum of all expense amounts."""
        result = db.session.query(db.func.sum(cls.amount)).scalar()
        return result or 0.0

    @classmethod
    def get_total_for_month(cls, year: int, month: int) -> float:
        """Return total spending for a specific month."""
        result = (
            db.session.query(db.func.sum(cls.amount))
            .filter(
                db.extract("year",  cls.date) == year,
                db.extract("month", cls.date) == month,
            )
            .scalar()
        )
        return result or 0.0

    @classmethod
    def get_category_totals(cls) -> dict[str, float]:
        """
        Return a dict mapping each category to its total spending.
        Ordered highest to lowest.
        """
        rows = (
            db.session.query(cls.category, db.func.sum(cls.amount))
            .group_by(cls.category)
            .order_by(db.func.sum(cls.amount).desc())
            .all()
        )
        return {cat: round(total, 2) for cat, total in rows}

    @classmethod
    def get_monthly_totals(cls) -> list[dict]:
        """
        Return a list of {month, total} dicts ordered chronologically.
        month is formatted as 'YYYY-MM'.
        """
        rows = (
            db.session.query(
                db.func.strftime("%Y-%m", cls.date).label("month"),
                db.func.sum(cls.amount).label("total"),
            )
            .group_by("month")
            .order_by("month")
            .all()
        )
        return [{"month": r.month, "total": round(r.total, 2)} for r in rows]

    @classmethod
    def get_recent(cls, limit: int = 5) -> list["Expense"]:
        """Return the most recent `limit` expenses."""
        return cls.query.order_by(cls.date.desc()).limit(limit).all()

    @classmethod
    def get_top_category(cls) -> str:
        """Return the category with the highest total spending, or '—'."""
        totals = cls.get_category_totals()
        return max(totals, key=totals.get) if totals else "—"

    @classmethod
    def get_count(cls) -> int:
        """Return total number of expense records."""
        return cls.query.count()
