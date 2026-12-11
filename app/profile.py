import sqlite3

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from app.auth import login_required
from app.database import get_db

profile = Blueprint("profile", __name__, url_prefix="/account")


@profile.route("/profile", methods=("GET", "POST"))
@login_required
def edit_profile():
    db = get_db()
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        if not full_name or len(full_name) > 100:
            flash("Name must contain 1 to 100 characters.", "error")
        elif "@" not in email or "." not in email.rsplit("@", 1)[-1]:
            flash("Enter a valid email address.", "error")
        else:
            try:
                db.execute("UPDATE users SET full_name = ?, email = ? WHERE id = ?",
                           (full_name, email, g.user["id"]))
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
                flash("That email address is already in use.", "error")
            else:
                flash("Your profile has been updated.", "success")
                return redirect(url_for("profile.edit_profile"))
    user = db.execute("SELECT id, full_name, email, role FROM users WHERE id = ?", (g.user["id"],)).fetchone()
    return render_template("account/profile.html", user=user)
