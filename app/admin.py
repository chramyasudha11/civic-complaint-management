import sqlite3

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
