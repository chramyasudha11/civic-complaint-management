import sqlite3

from werkzeug.security import generate_password_hash

from flask import Blueprint, flash, redirect, render_template, request, url_for
from app.auth import roles_required
from app.database import get_db

admin = Blueprint("admin", __name__, url_prefix="/admin")


@admin.get("/configuration")
@roles_required("admin")
def configuration():
    db = get_db()
    departments = db.execute("SELECT * FROM departments ORDER BY name").fetchall()
    wards = db.execute("SELECT * FROM wards ORDER BY name").fetchall()
    return render_template("staff/configuration.html", departments=departments, wards=wards)


@admin.post("/departments")
@roles_required("admin")
def create_department():
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()
    if not name or len(name) > 100:
        flash("Department name must contain 1 to 100 characters.", "error")
    else:
        try:
            db = get_db()
            db.execute("INSERT INTO departments (name, description) VALUES (?, ?)", (name, description[:500]))
            db.commit()
            flash("Department created.", "success")
        except sqlite3.IntegrityError:
            flash("A department with that name already exists.", "error")
    return redirect(url_for("admin.configuration"))


@admin.post("/wards")
@roles_required("admin")
def create_ward():
    name = request.form.get("name", "").strip()
    area = request.form.get("area", "").strip()
    if not name or len(name) > 100:
        flash("Ward name must contain 1 to 100 characters.", "error")
    else:
        try:
            db = get_db()
            db.execute("INSERT INTO wards (name, area) VALUES (?, ?)", (name, area[:120]))
            db.commit()
            flash("Ward created.", "success")
        except sqlite3.IntegrityError:
            flash("A ward with that name already exists.", "error")
    return redirect(url_for("admin.configuration"))


@admin.post("/departments/<int:department_id>/delete")
@roles_required("admin")
def delete_department(department_id):
    db = get_db()
    try:
        cursor = db.execute("DELETE FROM departments WHERE id = ?", (department_id,))
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        flash("This department is linked to complaints and cannot be deleted.", "error")
    else:
        flash("Department deleted." if cursor.rowcount else "Department not found.", "success" if cursor.rowcount else "error")
    return redirect(url_for("admin.configuration"))


@admin.post("/wards/<int:ward_id>/delete")
@roles_required("admin")
def delete_ward(ward_id):
    db = get_db()
    try:
        cursor = db.execute("DELETE FROM wards WHERE id = ?", (ward_id,))
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        flash("This ward is linked to complaints and cannot be deleted.", "error")
    else:
        flash("Ward deleted." if cursor.rowcount else "Ward not found.", "success" if cursor.rowcount else "error")
    return redirect(url_for("admin.configuration"))


@admin.post("/users/<int:user_id>/update")
@roles_required("admin")
def update_staff_user(user_id):
    db = get_db()
    user = db.execute("SELECT id, role FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None or user["role"] not in {"employee", "supervisor"}:
        flash("Only existing employee or supervisor accounts can be edited here.", "error")
        return redirect(url_for("admin.manage_users"))
    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    if not full_name or len(full_name) > 100:
        flash("Name must contain 1 to 100 characters.", "error")
    elif "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        flash("Enter a valid email address.", "error")
    else:
        try:
            db.execute("UPDATE users SET full_name = ?, email = ? WHERE id = ? AND role IN ('employee', 'supervisor')",
                       (full_name, email, user_id))
            db.commit()
        except sqlite3.IntegrityError:
            db.rollback()
            flash("Another account already uses that email address.", "error")
        else:
            flash("Staff account details updated.", "success")
    return redirect(url_for("admin.manage_users"))


@admin.route("/users", methods=("GET", "POST"))
@roles_required("admin")
def manage_users():
    db = get_db()
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "").strip()
        if not full_name or len(full_name) > 100:
            flash("Name must contain 1 to 100 characters.", "error")
        elif "@" not in email or "." not in email.rsplit("@", 1)[-1]:
            flash("Enter a valid email address.", "error")
        elif len(password) < 12:
            flash("Staff passwords must contain at least 12 characters.", "error")
        elif role not in {"employee", "supervisor"}:
            flash("Choose employee or supervisor as the staff role.", "error")
        else:
            try:
                db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                           (full_name, email, generate_password_hash(password), role))
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
                flash("An account with that email already exists.", "error")
            else:
                flash("Staff account created.", "success")
                return redirect(url_for("admin.manage_users"))
    search_term = request.args.get("q", "").strip()[:100]
    selected_role = request.args.get("role", "").strip()
    filters = ["role IN ('employee', 'supervisor')"]
    values = []
    if search_term:
        filters.append("(full_name LIKE ? OR email LIKE ?)")
        values.extend([f"%{search_term}%", f"%{search_term}%"])
    if selected_role in {"employee", "supervisor"}:
        filters.append("role = ?")
        values.append(selected_role)
    where_clause = " WHERE " + " AND ".join(filters)
    total = db.execute("SELECT COUNT(*) FROM users" + where_clause, values).fetchone()[0]
    per_page = 10
    page_count = max((total + per_page - 1) // per_page, 1)
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    page = min(page, page_count)
    users = db.execute(
        "SELECT id, full_name, email, role, created_at FROM users" + where_clause +
        " ORDER BY role, full_name, id LIMIT ? OFFSET ?",
        values + [per_page, (page - 1) * per_page],
    ).fetchall()
    return render_template("staff/users.html", users=users, search_term=search_term,
                           selected_role=selected_role, page=page, page_count=page_count, total=total)
