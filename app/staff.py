from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from app.auth import roles_required
from app.database import get_db

staff = Blueprint("staff", __name__)
ALLOWED_TRANSITIONS = {
    "submitted": {"under_review", "rejected"},
    "under_review": {"in_progress", "rejected"},
    "in_progress": {"resolved", "under_review"},
    "resolved": set(),
    "rejected": set(),
}


@staff.get("/staff")
@roles_required("employee", "supervisor", "admin")
def dashboard():
    return render_template("staff/dashboard.html", user=g.user)


@staff.get("/admin")
@roles_required("admin")
def admin_dashboard():
    return render_template("staff/admin.html", user=g.user)


@staff.get("/staff/complaints")
@roles_required("employee", "supervisor", "admin")
def complaint_queue():
    db = get_db()
    if g.user["role"] == "employee":
        complaints = db.execute(
            """SELECT c.id, c.title, c.category, c.status, c.priority, c.created_at, u.full_name AS citizen_name
               FROM complaints c JOIN users u ON u.id = c.citizen_id
               WHERE c.assigned_to = ? ORDER BY c.created_at""", (g.user["id"],)
        ).fetchall()
    else:
        complaints = db.execute(
            """SELECT c.id, c.title, c.category, c.status, c.priority, c.created_at, u.full_name AS citizen_name
               FROM complaints c JOIN users u ON u.id = c.citizen_id ORDER BY c.created_at"""
        ).fetchall()
    return render_template("staff/complaints.html", complaints=complaints, transitions=ALLOWED_TRANSITIONS)


@staff.post("/staff/complaints/<int:complaint_id>/status")
@roles_required("employee", "supervisor", "admin")
def update_complaint_status(complaint_id):
    db = get_db()
    complaint = db.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if complaint is None:
        return "Complaint not found.", 404
    if g.user["role"] == "employee" and complaint["assigned_to"] != g.user["id"]:
        return "This complaint is not assigned to you.", 403
    new_status = request.form.get("status", "").strip()
    if new_status not in ALLOWED_TRANSITIONS.get(complaint["status"], set()):
        flash("That status transition is not allowed.", "error")
        return redirect(url_for("staff.complaint_queue"))
    note = request.form.get("note", "").strip()[:500]
    db.execute("UPDATE complaints SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (new_status, complaint_id))
    db.execute(
        "INSERT INTO complaint_history (complaint_id, actor_id, old_status, new_status, note) VALUES (?, ?, ?, ?, ?)",
        (complaint_id, g.user["id"], complaint["status"], new_status, note or "Status updated by municipal staff"),
    )
    db.commit()
    flash("Complaint status updated.", "success")
    return redirect(url_for("staff.complaint_queue"))


@staff.get("/staff/assignments")
@roles_required("supervisor", "admin")
def assignment_board():
    db = get_db()
    employees = db.execute("SELECT id, full_name FROM users WHERE role = 'employee' ORDER BY full_name").fetchall()
    complaints = db.execute(
        """SELECT c.id, c.title, c.status, u.full_name AS employee_name
           FROM complaints c LEFT JOIN users u ON u.id = c.assigned_to
           WHERE c.status NOT IN ('resolved', 'rejected') ORDER BY c.created_at"""
    ).fetchall()
    return render_template("staff/assignments.html", employees=employees, complaints=complaints)


@staff.post("/staff/complaints/<int:complaint_id>/assign")
@roles_required("supervisor", "admin")
def assign_complaint(complaint_id):
    db = get_db()
    complaint = db.execute("SELECT id, status FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    employee_id = request.form.get("employee_id", "").strip()
    employee = db.execute("SELECT id FROM users WHERE id = ? AND role = 'employee'", (employee_id,)).fetchone()
    if complaint is None:
        return "Complaint not found.", 404
    if employee is None:
        flash("Choose an active employee account.", "error")
        return redirect(url_for("staff.assignment_board"))
    db.execute("UPDATE complaints SET assigned_to = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (employee["id"], complaint_id))
    db.execute(
        "INSERT INTO complaint_history (complaint_id, actor_id, old_status, new_status, note) VALUES (?, ?, ?, ?, ?)",
        (complaint_id, g.user["id"], complaint["status"], complaint["status"], "Complaint assigned to employee #" + str(employee["id"])),
    )
    db.execute(
        "INSERT INTO notifications (user_id, complaint_id, message) VALUES (?, ?, ?)",
        (employee["id"], complaint_id, "A civic complaint has been assigned to you."),
    )
    db.commit()
    flash("Complaint assigned successfully.", "success")
    return redirect(url_for("staff.assignment_board"))
