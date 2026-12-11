import functools
import sqlite3

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app.database import get_db, init_db

auth = Blueprint("auth", __name__)


@auth.before_app_request
def load_logged_in_user():
    user_id = session.get("user_id")
    g.user = get_db().execute(
        "SELECT id, full_name, email, role FROM users WHERE id = ?", (user_id,)
    ).fetchone() if user_id else None


def roles_required(*allowed_roles):
    def decorator(view):
        @functools.wraps(view)
        @login_required
        def wrapped_view(**kwargs):
            if g.user["role"] not in allowed_roles:
                return render_template("errors/forbidden.html"), 403
            return view(**kwargs)
        return wrapped_view
    return decorator


def login_required(view):
    @functools.wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(**kwargs)
    return wrapped_view


@auth.route("/register", methods=("GET", "POST"))
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        error = None
        if not full_name:
            error = "Full name is required."
        elif "@" not in email or "." not in email.rsplit("@", 1)[-1]:
            error = "Enter a valid email address."
        elif len(password) < 8:
            error = "Password must contain at least 8 characters."
        if error is None:
            try:
                db = get_db()
                cursor = db.execute(
                    "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, 'citizen')",
                    (full_name, email, generate_password_hash(password)),
                )
                db.commit()
            except sqlite3.IntegrityError:
                error = "An account with that email already exists."
            else:
                session.clear()
                session["user_id"] = cursor.lastrowid
                return redirect(url_for("citizen.dashboard"))
        flash(error, "error")
    return render_template("auth/register.html")


@auth.route("/login", methods=("GET", "POST"))
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Incorrect email or password.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("citizen.dashboard"))
    return render_template("auth/login.html")


@auth.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("index"))
