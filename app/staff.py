import csv
from io import StringIO

from flask import Blueprint, current_app, flash, g, make_response, redirect, render_template, request, url_for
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
    filters = []
    values = []
    if g.user["role"] == "employee":
        filters.append("c.assigned_to = ?")
        values.append(g.user["id"])
    search_term = request.args.get("q", "").strip()[:100]
    selected_status = request.args.get("status", "").strip()
    selected_category = request.args.get("category", "").strip()
    selected_ward = request.args.get("ward_id", "").strip()
    selected_priority = request.args.get("priority", "").strip().lower()
    selected_department = request.args.get("department_id", "").strip()
    selected_sort = request.args.get("sort", "newest").strip()
    if selected_sort not in {"newest", "oldest", "priority_high", "priority_low"}:
        selected_sort = "newest"
    order_by = {
        "newest": "c.created_at DESC, c.id DESC",
        "oldest": "c.created_at ASC, c.id ASC",
        "priority_high": "CASE c.priority WHEN 'urgent' THEN 1 WHEN 'high' THEN 2 WHEN 'normal' THEN 3 ELSE 4 END, c.created_at ASC",
        "priority_low": "CASE c.priority WHEN 'low' THEN 1 WHEN 'normal' THEN 2 WHEN 'high' THEN 3 ELSE 4 END, c.created_at DESC",
    }[selected_sort]
    if search_term:
        filters.append("(c.title LIKE ? OR c.description LIKE ? OR CAST(c.id AS TEXT) = ?)")
        values.extend([f"%{search_term}%", f"%{search_term}%", search_term.lstrip("#")])
    if selected_status:
        filters.append("c.status = ?")
        values.append(selected_status)
    if selected_category:
        filters.append("c.category = ?")
        values.append(selected_category)
    if selected_ward:
        filters.append("c.ward_id = ?")
        values.append(int(selected_ward) if selected_ward.isdigit() else -1)
    if selected_priority:
        filters.append("c.priority = ?")
        values.append(selected_priority if selected_priority in {"low", "normal", "high", "urgent"} else "__invalid__")
    if selected_department:
        filters.append("c.department_id = ?")
        values.append(int(selected_department) if selected_department.isdigit() else -1)
    where_clause = " WHERE " + " AND ".join(filters) if filters else ""
    total = db.execute("SELECT COUNT(*) FROM complaints c" + where_clause, values).fetchone()[0]
    per_page = 10
    page_count = max((total + per_page - 1) // per_page, 1)
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    page = min(page, page_count)
    complaints = db.execute(
        """SELECT c.id, c.title, c.category, c.status, c.priority, c.created_at,
                  u.full_name AS citizen_name, w.name AS ward_name, d.name AS department_name
           FROM complaints c JOIN users u ON u.id = c.citizen_id
           LEFT JOIN wards w ON w.id = c.ward_id
           LEFT JOIN departments d ON d.id = c.department_id""" + where_clause +
        " ORDER BY " + order_by + " LIMIT ? OFFSET ?", values + [per_page, (page - 1) * per_page]
    ).fetchall()
    categories = db.execute("SELECT DISTINCT category FROM complaints ORDER BY category").fetchall()
    wards = db.execute("SELECT id, name FROM wards ORDER BY name").fetchall()
    departments = db.execute("SELECT id, name FROM departments ORDER BY name").fetchall()
    return render_template("staff/complaints.html", complaints=complaints, transitions=ALLOWED_TRANSITIONS,
                           search_term=search_term, selected_status=selected_status,
                           selected_category=selected_category, categories=categories,
                           selected_ward=selected_ward, wards=wards, selected_priority=selected_priority,
                           selected_department=selected_department, departments=departments,
                           page=page, page_count=page_count, total=total, selected_sort=selected_sort)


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
    if new_status == "resolved" and len(note) < 20:
        flash("Add a resolution note of at least 20 characters before resolving this complaint.", "error")
        return redirect(url_for("staff.complaint_queue"))
    db.execute("UPDATE complaints SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (new_status, complaint_id))
    db.execute(
        "INSERT INTO complaint_history (complaint_id, actor_id, old_status, new_status, note) VALUES (?, ?, ?, ?, ?)",
        (complaint_id, g.user["id"], complaint["status"], new_status, note or "Status updated by municipal staff"),
    )
    db.execute(
        "INSERT INTO notifications (user_id, complaint_id, message) VALUES (?, ?, ?)",
        (complaint["citizen_id"], complaint_id,
         "Your complaint status changed from " + complaint["status"].replace("_", " ") +
         " to " + new_status.replace("_", " ") + "."),
    )
    db.commit()
    flash("Complaint status updated.", "success")
    return redirect(url_for("staff.complaint_queue"))


@staff.get("/staff/assignments")
@roles_required("supervisor", "admin")
def assignment_board():
    db = get_db()
    employees = db.execute("""SELECT u.id, u.full_name, COUNT(c.id) AS active_count FROM users u LEFT JOIN complaints c ON c.assigned_to = u.id AND c.status NOT IN ('resolved', 'rejected') WHERE u.role = 'employee' GROUP BY u.id, u.full_name ORDER BY u.full_name""").fetchall()
    search_term = request.args.get("q", "").strip()[:100]
    selected_status = request.args.get("status", "").strip()
    selected_assignment = request.args.get("assignment", "").strip()
    filters = ["c.status NOT IN ('resolved', 'rejected')"]
    values = []
    if search_term:
        filters.append("(c.title LIKE ? OR CAST(c.id AS TEXT) = ?)")
        values.extend([f"%{search_term}%", search_term.lstrip("#")])
    if selected_status in {"submitted", "under_review", "in_progress"}:
        filters.append("c.status = ?")
        values.append(selected_status)
    else:
        selected_status = ""
    if selected_assignment == "unassigned":
        filters.append("c.assigned_to IS NULL")
    elif selected_assignment == "assigned":
        filters.append("c.assigned_to IS NOT NULL")
    else:
        selected_assignment = ""
    complaints = db.execute(
        """SELECT c.id, c.title, c.status, u.full_name AS employee_name
           FROM complaints c LEFT JOIN users u ON u.id = c.assigned_to
           WHERE """ + " AND ".join(filters) + " ORDER BY c.created_at, c.id",
        values,
    ).fetchall()
    return render_template("staff/assignments.html", employees=employees, complaints=complaints,
                           search_term=search_term, selected_status=selected_status,
                           selected_assignment=selected_assignment)


@staff.post("/staff/complaints/<int:complaint_id>/assign")
@roles_required("supervisor", "admin")
def assign_complaint(complaint_id):
    db = get_db()
    complaint = db.execute("SELECT id, citizen_id, assigned_to, status FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    employee_id = request.form.get("employee_id", "").strip()
    employee = db.execute("SELECT id FROM users WHERE id = ? AND role = 'employee'", (employee_id,)).fetchone()
    if complaint is None:
        return "Complaint not found.", 404
    if employee is None:
        flash("Choose an active employee account.", "error")
        return redirect(url_for("staff.assignment_board"))
    previous_employee_id = complaint["assigned_to"]
    if previous_employee_id == employee["id"]:
        flash("This complaint is already assigned to that employee.", "info")
        return redirect(url_for("staff.assignment_board"))
    workload_limit = current_app.config.get("MAX_ACTIVE_COMPLAINTS_PER_EMPLOYEE", 10)
    active_count = db.execute("SELECT COUNT(*) FROM complaints WHERE assigned_to = ? AND status NOT IN ('resolved', 'rejected')", (employee["id"],)).fetchone()[0]
    if active_count >= workload_limit:
        flash("This employee has reached the active complaint workload limit.", "error")
        return redirect(url_for("staff.assignment_board"))
    db.execute("UPDATE complaints SET assigned_to = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (employee["id"], complaint_id))
    assignment_note = "Complaint assigned to employee #" + str(employee["id"])
    if previous_employee_id is not None:
        assignment_note = "Complaint reassigned from employee #" + str(previous_employee_id) + " to employee #" + str(employee["id"])
    db.execute(
        "INSERT INTO complaint_history (complaint_id, actor_id, old_status, new_status, note) VALUES (?, ?, ?, ?, ?)",
        (complaint_id, g.user["id"], complaint["status"], complaint["status"], assignment_note),
    )
    db.execute(
        "INSERT INTO notifications (user_id, complaint_id, message) VALUES (?, ?, ?)",
        (employee["id"], complaint_id, "A civic complaint has been assigned to you."),
    )
    if previous_employee_id is not None:
        db.execute(
            "INSERT INTO notifications (user_id, complaint_id, message) VALUES (?, ?, ?)",
            (previous_employee_id, complaint_id, "A civic complaint previously assigned to you has been reassigned."),
        )
    db.execute(
        "INSERT INTO notifications (user_id, complaint_id, message) VALUES (?, ?, ?)",
        (complaint["citizen_id"], complaint_id, "A municipal employee has been assigned to your complaint."),
    )
    db.commit()
    flash("Complaint assigned successfully.", "success")
    return redirect(url_for("staff.assignment_board"))


@staff.post("/staff/complaints/<int:complaint_id>/priority")
@roles_required("supervisor", "admin")
def update_complaint_priority(complaint_id):
    db = get_db()
    complaint = db.execute("SELECT id, citizen_id, assigned_to, status FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if complaint is None:
        return "Complaint not found.", 404
    priority = request.form.get("priority", "").strip().lower()
    if priority not in {"low", "normal", "high", "urgent"}:
        flash("Choose a valid priority level.", "error")
        return redirect(url_for("staff.assignment_board"))
    db.execute("UPDATE complaints SET priority = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (priority, complaint_id))
    db.execute(
        "INSERT INTO complaint_history (complaint_id, actor_id, old_status, new_status, note) VALUES (?, ?, ?, ?, ?)",
        (complaint_id, g.user["id"], complaint["status"], complaint["status"], "Priority changed to " + priority),
    )
    db.execute(
        "INSERT INTO notifications (user_id, complaint_id, message) VALUES (?, ?, ?)",
        (complaint["citizen_id"], complaint_id, "The priority of your complaint was changed to " + priority + "."),
    )
    if complaint["assigned_to"] is not None:
        db.execute(
            "INSERT INTO notifications (user_id, complaint_id, message) VALUES (?, ?, ?)",
            (complaint["assigned_to"], complaint_id, "The priority of your assigned complaint changed to " + priority + "."),
        )
    db.commit()
    flash("Complaint priority updated.", "success")
    return redirect(url_for("staff.assignment_board"))


@staff.get("/staff/analytics")
@roles_required("supervisor", "admin")
def analytics():
    db = get_db()
    totals = db.execute(
        """SELECT COUNT(*) AS total,
                  SUM(CASE WHEN status IN ('submitted', 'under_review', 'in_progress') THEN 1 ELSE 0 END) AS open_count,
                  SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END) AS resolved_count,
                  SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected_count,
                  SUM(CASE WHEN priority = 'urgent' THEN 1 ELSE 0 END) AS urgent_count
           FROM complaints"""
    ).fetchone()
    sla_metrics = db.execute(
        """SELECT
             SUM(CASE WHEN due_at IS NOT NULL AND julianday(due_at) < julianday('now')
                       AND status NOT IN ('resolved', 'rejected') THEN 1 ELSE 0 END) AS overdue_open,
             SUM(CASE WHEN due_at IS NOT NULL AND status = 'resolved'
                       AND julianday(updated_at) > julianday(due_at) THEN 1 ELSE 0 END) AS resolved_after_due,
             ROUND(AVG(CASE WHEN status = 'resolved'
                       THEN (julianday(updated_at) - julianday(created_at)) * 24 END), 1) AS average_resolution_hours
           FROM complaints"""
    ).fetchone()
    by_category = db.execute("SELECT category, COUNT(*) AS count FROM complaints GROUP BY category ORDER BY count DESC, category").fetchall()
    by_status = db.execute("SELECT status, COUNT(*) AS count FROM complaints GROUP BY status ORDER BY count DESC, status").fetchall()
    feedback = db.execute("SELECT ROUND(AVG(rating), 2) AS average_rating, COUNT(*) AS responses FROM feedback").fetchone()
    monthly_trends = db.execute(
        """WITH RECURSIVE months(month_start, month_label) AS (
               SELECT date('now', 'start of month', '-11 months'),
                      strftime('%Y-%m', date('now', 'start of month', '-11 months'))
               UNION ALL
               SELECT date(month_start, '+1 month'), strftime('%Y-%m', date(month_start, '+1 month'))
               FROM months WHERE month_start < date('now', 'start of month')
           )
           SELECT months.month_label,
                  COUNT(c.id) AS total_count,
                  SUM(CASE WHEN c.status = 'resolved' THEN 1 ELSE 0 END) AS resolved_count
           FROM months LEFT JOIN complaints c
             ON strftime('%Y-%m', c.created_at) = months.month_label
           GROUP BY months.month_label ORDER BY months.month_start"""
    ).fetchall()
    by_department = db.execute(
        """SELECT COALESCE(d.name, 'Unassigned department') AS department_name,
                  COUNT(c.id) AS total_count,
                  SUM(CASE WHEN c.status IN ('submitted', 'under_review', 'in_progress') THEN 1 ELSE 0 END) AS open_count,
                  SUM(CASE WHEN c.status = 'resolved' THEN 1 ELSE 0 END) AS resolved_count,
                  ROUND(100.0 * SUM(CASE WHEN c.status = 'resolved' THEN 1 ELSE 0 END) / NULLIF(COUNT(c.id), 0), 1) AS resolution_rate
           FROM complaints c LEFT JOIN departments d ON d.id = c.department_id
           GROUP BY d.id, d.name
           ORDER BY total_count DESC, department_name"""
    ).fetchall()
    feedback_by_department = db.execute(
        """SELECT COALESCE(d.name, 'Unassigned department') AS department_name,
                  COUNT(f.id) AS response_count,
                  ROUND(AVG(f.rating), 2) AS average_rating,
                  SUM(CASE WHEN f.rating <= 2 THEN 1 ELSE 0 END) AS low_rating_count
           FROM feedback f
           JOIN complaints c ON c.id = f.complaint_id
           LEFT JOIN departments d ON d.id = c.department_id
           GROUP BY d.id, d.name
           ORDER BY response_count DESC, department_name"""
    ).fetchall()
    by_ward = db.execute(
        """SELECT COALESCE(w.name, 'Unassigned ward') AS ward_name,
                  COUNT(c.id) AS total_count,
                  SUM(CASE WHEN c.status IN ('submitted', 'under_review', 'in_progress') THEN 1 ELSE 0 END) AS open_count,
                  SUM(CASE WHEN c.status = 'resolved' THEN 1 ELSE 0 END) AS resolved_count
           FROM complaints c LEFT JOIN wards w ON w.id = c.ward_id
           GROUP BY w.id, w.name
           ORDER BY total_count DESC, ward_name"""
    ).fetchall()
    return render_template("staff/analytics.html", totals=totals, by_category=by_category,
                           by_status=by_status, feedback=feedback, by_ward=by_ward, by_department=by_department, monthly_trends=monthly_trends, sla_metrics=sla_metrics, feedback_by_department=feedback_by_department)


@staff.get("/staff/reports/feedback.csv")
@roles_required("supervisor", "admin")
def export_feedback():
    rows = get_db().execute(
        """SELECT f.id, f.rating, f.comment, f.created_at,
                  c.id AS complaint_id, c.title AS complaint_title,
                  citizen.full_name AS citizen_name, d.name AS department_name,
                  w.name AS ward_name
           FROM feedback f
           JOIN complaints c ON c.id = f.complaint_id
           JOIN users citizen ON citizen.id = f.citizen_id
           LEFT JOIN departments d ON d.id = c.department_id
           LEFT JOIN wards w ON w.id = c.ward_id
           ORDER BY f.created_at DESC, f.id DESC"""
    ).fetchall()
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["Feedback reference", "Complaint reference", "Complaint", "Citizen",
                     "Rating", "Comment", "Department", "Ward", "Submitted"])
    for row in rows:
        values = [row["id"], row["complaint_id"], row["complaint_title"], row["citizen_name"],
                  row["rating"], row["comment"] or "", row["department_name"] or "",
                  row["ward_name"] or "", row["created_at"]]
        writer.writerow([("'" + value if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")) else value)
                         for value in values])
    response = make_response(output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=civic-complaint-feedback.csv"
    return response


@staff.get("/staff/reports/history.csv")
@roles_required("supervisor", "admin")
def export_complaint_history():
    db = get_db()
    rows = db.execute(
        """SELECT h.id, h.complaint_id, c.title AS complaint_title,
                  citizen.full_name AS citizen_name, actor.full_name AS actor_name,
                  h.old_status, h.new_status, h.note, h.created_at
           FROM complaint_history h
           JOIN complaints c ON c.id = h.complaint_id
           JOIN users citizen ON citizen.id = c.citizen_id
           LEFT JOIN users actor ON actor.id = h.actor_id
           ORDER BY h.created_at DESC, h.id DESC"""
    ).fetchall()
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["Event reference", "Complaint reference", "Complaint", "Citizen", "Actor",
                     "Previous status", "New status", "Event note", "Recorded at"])
    for row in rows:
        values = [row["id"], row["complaint_id"], row["complaint_title"], row["citizen_name"],
                  row["actor_name"] or "System", row["old_status"] or "",
                  row["new_status"], row["note"] or "", row["created_at"]]
        writer.writerow([("'" + value if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")) else value)
                         for value in values])
    response = make_response(output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=civic-complaint-history.csv"
    return response


@staff.get("/staff/reports/complaints.csv")
@roles_required("supervisor", "admin")
def export_complaints():
    db = get_db()
    rows = db.execute(
        """SELECT c.id, c.title, c.category, c.status, c.priority, c.created_at, c.updated_at, c.due_at,
                  citizen.full_name AS citizen_name, citizen.email AS citizen_email,
                  employee.full_name AS assigned_employee, d.name AS department, w.name AS ward
           FROM complaints c JOIN users citizen ON citizen.id = c.citizen_id
           LEFT JOIN users employee ON employee.id = c.assigned_to
           LEFT JOIN departments d ON d.id = c.department_id
           LEFT JOIN wards w ON w.id = c.ward_id
           ORDER BY c.created_at DESC, c.id DESC"""
    ).fetchall()
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["Reference", "Title", "Category", "Status", "Priority", "Citizen", "Citizen email", "Assigned employee", "Department", "Ward", "Submitted", "Updated", "Response target"])
    for row in rows:
        writer.writerow([row["id"], row["title"], row["category"], row["status"], row["priority"], row["citizen_name"], row["citizen_email"], row["assigned_employee"] or "", row["department"] or "", row["ward"] or "", row["created_at"], row["updated_at"], row["due_at"] or ""])
    response = make_response(output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=civic-complaints-report.csv"
    return response


@staff.get("/staff/department-routing")
@roles_required("supervisor", "admin")
def department_routing():
    db = get_db()
    departments = db.execute("SELECT id, name FROM departments ORDER BY name").fetchall()
    complaints = db.execute(
        """SELECT c.id, c.title, c.status, d.name AS department_name
           FROM complaints c LEFT JOIN departments d ON d.id = c.department_id
           WHERE c.status NOT IN ('resolved', 'rejected') ORDER BY c.created_at DESC"""
    ).fetchall()
    return render_template("staff/department_routing.html", departments=departments, complaints=complaints)


@staff.post("/staff/complaints/<int:complaint_id>/department")
@roles_required("supervisor", "admin")
def route_complaint_department(complaint_id):
    db = get_db()
    complaint = db.execute("SELECT id, citizen_id, status FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if complaint is None:
        return "Complaint not found.", 404
    department_id = request.form.get("department_id", "").strip()
    department = db.execute("SELECT id, name FROM departments WHERE id = ?", (department_id,)).fetchone()
    if department is None:
        flash("Choose a valid department.", "error")
        return redirect(url_for("staff.department_routing"))
    db.execute("UPDATE complaints SET department_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (department["id"], complaint_id))
    db.execute("INSERT INTO complaint_history (complaint_id, actor_id, old_status, new_status, note) VALUES (?, ?, ?, ?, ?)",
               (complaint_id, g.user["id"], complaint["status"], complaint["status"], "Routed to department: " + department["name"]))
    db.execute("INSERT INTO notifications (user_id, complaint_id, message) VALUES (?, ?, ?)",
               (complaint["citizen_id"], complaint_id, "Your complaint was routed to " + department["name"] + "."))
    db.commit()
    flash("Complaint routed to department.", "success")
    return redirect(url_for("staff.department_routing"))


@staff.get("/staff/overdue")
@roles_required("supervisor", "admin")
def overdue_complaints():
    complaints = get_db().execute(
        """SELECT c.id, c.title, c.status, c.priority, c.due_at, c.escalated_at,
                  citizen.full_name AS citizen_name, employee.full_name AS employee_name
           FROM complaints c JOIN users citizen ON citizen.id = c.citizen_id
           LEFT JOIN users employee ON employee.id = c.assigned_to
           WHERE c.due_at IS NOT NULL AND julianday(c.due_at) < julianday('now')
             AND c.status NOT IN ('resolved', 'rejected')
           ORDER BY c.due_at ASC"""
    ).fetchall()
    return render_template("staff/overdue.html", complaints=complaints)


@staff.post("/staff/complaints/<int:complaint_id>/escalate")
@roles_required("supervisor", "admin")
def escalate_complaint(complaint_id):
    db = get_db()
    complaint = db.execute("SELECT id, citizen_id, status, escalated_at FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if complaint is None:
        return "Complaint not found.", 404
    if complaint["status"] in {"resolved", "rejected"}:
        flash("Closed complaints cannot be escalated.", "error")
        return redirect(url_for("staff.overdue_complaints"))
    if complaint["escalated_at"]:
        flash("This complaint has already been escalated.", "warning")
        return redirect(url_for("staff.overdue_complaints"))
    db.execute("UPDATE complaints SET priority = 'urgent', escalated_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (complaint_id,))
    db.execute("INSERT INTO complaint_history (complaint_id, actor_id, old_status, new_status, note) VALUES (?, ?, ?, ?, ?)",
               (complaint_id, g.user["id"], complaint["status"], complaint["status"], "SLA escalation: complaint marked urgent"))
    managers = db.execute("SELECT id FROM users WHERE role IN ('supervisor', 'admin')").fetchall()
    for manager in managers:
        db.execute("INSERT INTO notifications (user_id, complaint_id, message) VALUES (?, ?, ?)",
                   (manager["id"], complaint_id, "An overdue civic complaint has been escalated."))
    db.execute("INSERT INTO notifications (user_id, complaint_id, message) VALUES (?, ?, ?)",
               (complaint["citizen_id"], complaint_id, "Your complaint has been escalated for urgent attention."))
    db.commit()
    flash("Complaint escalated and marked urgent.", "success")
    return redirect(url_for("staff.overdue_complaints"))


@staff.get("/staff/workload")
@roles_required("employee", "supervisor", "admin")
def workload():
    db = get_db()
    if g.user["role"] == "employee":
        rows = db.execute(
            """SELECT u.id, u.full_name,
                      SUM(CASE WHEN c.status NOT IN ('resolved', 'rejected') THEN 1 ELSE 0 END) AS active_count,
                      SUM(CASE WHEN c.status NOT IN ('resolved', 'rejected') AND c.priority = 'urgent' THEN 1 ELSE 0 END) AS urgent_count,
                      SUM(CASE WHEN c.status = 'resolved' THEN 1 ELSE 0 END) AS resolved_count,
                      ROUND(AVG(CASE WHEN c.status = 'resolved' THEN (julianday(c.updated_at) - julianday(c.created_at)) * 24 END), 1) AS average_resolution_hours
               FROM users u LEFT JOIN complaints c ON c.assigned_to = u.id
               WHERE u.id = ? GROUP BY u.id, u.full_name""", (g.user["id"],)
        ).fetchall()
    else:
        rows = db.execute(
            """SELECT u.id, u.full_name,
                      SUM(CASE WHEN c.status NOT IN ('resolved', 'rejected') THEN 1 ELSE 0 END) AS active_count,
                      SUM(CASE WHEN c.status NOT IN ('resolved', 'rejected') AND c.priority = 'urgent' THEN 1 ELSE 0 END) AS urgent_count,
                      SUM(CASE WHEN c.status = 'resolved' THEN 1 ELSE 0 END) AS resolved_count,
                      ROUND(AVG(CASE WHEN c.status = 'resolved' THEN (julianday(c.updated_at) - julianday(c.created_at)) * 24 END), 1) AS average_resolution_hours
               FROM users u LEFT JOIN complaints c ON c.assigned_to = u.id
               WHERE u.role = 'employee' GROUP BY u.id, u.full_name ORDER BY active_count DESC, u.full_name"""
        ).fetchall()
    return render_template("staff/workload.html", employees=rows)
