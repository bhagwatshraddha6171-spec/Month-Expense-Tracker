from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import (Blueprint, render_template, request, redirect,
                   url_for, flash, abort)
from flask_login import login_required, current_user

from app import db
from app.models import Transaction

main = Blueprint("main", __name__)

CATEGORIES = ["Food", "Travel", "Rent", "Bills", "Shopping",
              "Health", "Entertainment", "Salary", "Other"]


# ---------- Helper functions ----------

def get_owned_or_404(txn_id):
    """Return the transaction only if it belongs to the logged-in user."""
    txn = db.session.get(Transaction, txn_id)
    if txn is None or txn.user_id != current_user.id:
        abort(404)
    return txn


def parse_transaction_form(form):
    """Validate form data. Returns (data_dict, error_message)."""
    try:
        amount = Decimal(form.get("amount", "").strip())
        if amount <= 0 or amount >= Decimal("100000000"):
            raise InvalidOperation
        amount = amount.quantize(Decimal("0.01"))
    except InvalidOperation:
        return None, "Enter a valid positive amount."

    txn_type = form.get("type", "")
    if txn_type not in ("income", "expense"):
        return None, "Type must be income or expense."

    category = form.get("category", "").strip()
    if not category or len(category) > 50:
        return None, "Category is required."

    try:
        txn_date = datetime.strptime(form.get("date", ""), "%Y-%m-%d").date()
    except ValueError:
        return None, "Enter a valid date."

    description = form.get("description", "").strip()[:200]

    return {"amount": amount, "type": txn_type, "category": category,
            "date": txn_date, "description": description}, None


def month_range(month_str):
    """'2026-11' -> (date(2026,11,1), date(2026,12,1)). Returns None if invalid."""
    try:
        start = datetime.strptime(month_str, "%Y-%m").date()
    except ValueError:
        return None
    end = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    return start, end


# ---------- Routes ----------

@main.route("/")
@login_required
def dashboard():
    month = request.args.get("month", "")
    category = request.args.get("category", "")

    query = Transaction.query.filter_by(user_id=current_user.id)

    if month and (rng := month_range(month)):
        query = query.filter(Transaction.date >= rng[0], Transaction.date < rng[1])
    if category:
        query = query.filter_by(category=category)

    txns = query.order_by(Transaction.date.desc(), Transaction.id.desc()).all()

    zero = Decimal("0.00")
    income = sum((t.amount for t in txns if t.type == "income"), zero)
    expense = sum((t.amount for t in txns if t.type == "expense"), zero)

    # Expense totals per category for the chart
    totals = {}
    for t in txns:
        if t.type == "expense":
            totals[t.category] = totals.get(t.category, zero) + t.amount

    return render_template(
        "dashboard.html",
        txns=txns,
        income=income,
        expense=expense,
        balance=income - expense,
        labels=list(totals.keys()),
        values=[float(v) for v in totals.values()],
        categories=CATEGORIES,
        selected_month=month,
        selected_category=category,
        today=date.today().isoformat(),
    )


@main.route("/add", methods=["POST"])
@login_required
def add():
    data, error = parse_transaction_form(request.form)
    if error:
        flash(error, "danger")
    else:
        db.session.add(Transaction(user_id=current_user.id, **data))
        db.session.commit()
        flash("Transaction added.", "success")
    return redirect(url_for("main.dashboard"))


@main.route("/edit/<int:txn_id>", methods=["GET", "POST"])
@login_required
def edit(txn_id):
    txn = get_owned_or_404(txn_id)

    if request.method == "POST":
        data, error = parse_transaction_form(request.form)
        if error:
            flash(error, "danger")
        else:
            for key, value in data.items():
                setattr(txn, key, value)
            db.session.commit()
            flash("Transaction updated.", "success")
            return redirect(url_for("main.dashboard"))

    return render_template("edit.html", txn=txn, categories=CATEGORIES)


@main.route("/delete/<int:txn_id>", methods=["POST"])
@login_required
def delete(txn_id):
    txn = get_owned_or_404(txn_id)
    db.session.delete(txn)
    db.session.commit()
    flash("Transaction deleted.", "info")
    return redirect(url_for("main.dashboard"))