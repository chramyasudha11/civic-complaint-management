from datetime import datetime, timedelta

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for
from app.auth import login_required
from app.database import get_db

citizen = Blueprint("citizen", __name__, url_prefix="/citizen")
CATEGORIES = ("Road and potholes", "Water supply", "Drainage", "Street lighting", "Waste management", "Public safety", "Other")


@citizen.get("/")
@login_required
def dashboard():
    if g.user["role"] != "citizen":
        return "This dashboard is for citizens only.", 403
    db = get_db()
    summary = db.execute(
        """SELECT COUNT(*) AS total,
                  SUM(CASE WHEN status IN ('submitted', 'under_review', 'in_progress') THEN 1 ELSE 0 END) AS active,
                  SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END) AS resolved
           FROM complaints WHERE citizen_id = ?""", (g.user["id"],)
    ).fetchone()
    recent = db.execute(
        "SELECT id, title, status, created_at FROM complaints WHERE citizen_id = ? ORDER BY created_at DESC, id DESC LIMIT 5",
        (g.user["id"],),
    ).fetchall()
    return render_template("citizen/dashboard.html", user=g.user, summary=summary, recent=recent)


@citizen.route("/complaints/new", methods=("GET", "POST"))
@login_required
def new_complaint():
    if g.user["role"] != "citizen":
        return "Citizen access required.", 403
    db = get_db()
    wards = db.execute("SELECT id, name, area FROM wards ORDER BY name").fetchall()
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        ward_value = request.form.get("ward_id", "").strip()
        error = None
        if len(title) < 5 or len(title) > 120:
            error = "Title must contain between 5 and 120 characters."
        elif category not in CATEGORIES:
            error = "Choose a valid complaint category."
        elif len(description) < 20 or len(description) > 5000:
            error = "Description must contain between 20 and 5000 characters."
        ward_id = None
        if error is None and ward_value:
            if not ward_value.isdigit():
                error = "Choose a valid ward."
            else:
                ward = db.execute("SELECT id FROM wards WHERE id = ?", (int(ward_value),)).fetchone()
                if ward is None:
                    error = "The selected ward does not exist."
                else:
                    ward_id = int(ward_value)
        if error is None:
            cursor = db.execute(
                "INSERT INTO complaints (citizen_id, ward_id, title, category, description, due_at) VALUES (?, ?, ?, ?, ?, ?)",
                (g.user["id"], ward_id, title, category, description, (datetime.utcnow() + timedelta(hours=current_app.config.get("COMPLAINT_SLA_HOURS", 72))).isoformat(timespec="seconds")),
            )
            complaint_id = cursor.lastrowid
            db.execute(
                "INSERT INTO complaint_history (complaint_id, actor_id, old_status, new_status, note) VALUES (?, ?, NULL, 'submitted', ?)",
                (complaint_id, g.user["id"], "Complaint submitted by citizen"),
            )
            db.commit()
            flash("Your complaint has been submitted.", "success")
            return redirect(url_for("citizen.complaint_detail", complaint_id=complaint_id))
        flash(error, "error")
    return render_template("citizen/new_complaint.html", categories=CATEGORIES, wards=wards)


@citizen.get("/complaints")
@login_required
def complaint_list():
    if g.user["role"] != "citizen":
        return "Citizen access required.", 403
    db = get_db()
    search_term = request.args.get("q", "").strip()[:100]
    selected_status = request.args.get("status", "").strip()
    selected_category = request.args.get("category", "").strip()
    selected_priority = request.args.get("priority", "").strip().lower()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()
    for value in (date_from, date_to):
        if value:
            try:
                datetime.strptime(value, "%Y-%m-%d")
            except ValueError:
                if value == date_from:
                    date_from = ""
                if value == date_to:
                    date_to = ""
    filters = ["citizen_id = ?"]
    values = [g.user["id"]]
    if search_term:
        filters.append("(title LIKE ? OR description LIKE ? OR CAST(id AS TEXT) = ?)")
        values.extend([f"%{search_term}%", f"%{search_term}%", search_term.lstrip("#")])
    if selected_status in {"submitted", "under_review", "in_progress", "resolved", "rejected"}:
        filters.append("status = ?")
        values.append(selected_status)
    if selected_category in CATEGORIES:
        filters.append("category = ?")
        values.append(selected_category)
    if selected_priority:
        filters.append("priority = ?")
        values.append(selected_priority if selected_priority in {"low", "normal", "high", "urgent"} else "__invalid__")
    if date_from:
        filters.append("date(created_at) >= date(?)")
        values.append(date_from)
    if date_to:
        filters.append("date(created_at) <= date(?)")
        values.append(date_to)
    categories = db.execute("SELECT DISTINCT category FROM complaints WHERE citizen_id = ? ORDER BY category", (g.user["id"],)).fetchall()
    where_clause = " AND ".join(filters)
    total = db.execute("SELECT COUNT(*) FROM complaints WHERE " + where_clause, values).fetchone()[0]
    per_page = 10
    page_count = max((total + per_page - 1) // per_page, 1)
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    page = min(page, page_count)
    complaints = db.execute(
        "SELECT id, title, category, status, priority, created_at FROM complaints WHERE " + where_clause +
        " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
        values + [per_page, (page - 1) * per_page],
    ).fetchall()
    return render_template("citizen/complaints.html", complaints=complaints, search_term=search_term,
                           selected_status=selected_status, selected_category=selected_category, selected_priority=selected_priority,
                           categories=categories, page=page, page_count=page_count, total=total,
                           date_from=date_from, date_to=date_to)


@citizen.get("/complaints/<int:complaint_id>")
@login_required
def complaint_detail(complaint_id):
    if g.user["role"] != "citizen":
        return "Citizen access required.", 403
    db = get_db()
    complaint = db.execute(
        """SELECT c.*, w.name AS ward_name, d.name AS department_name
           FROM complaints c LEFT JOIN wards w ON w.id = c.ward_id
           LEFT JOIN departments d ON d.id = c.department_id
           WHERE c.id = ? AND c.citizen_id = ?""",
        (complaint_id, g.user["id"]),
    ).fetchone()
    if complaint is None:
        from flask import abort
        abort(404)
    history = db.execute(
        """SELECT h.new_status, h.note, h.created_at, u.full_name AS actor_name
           FROM complaint_history h LEFT JOIN users u ON u.id = h.actor_id
           WHERE h.complaint_id = ? ORDER BY h.created_at DESC, h.id DESC""",
        (complaint_id,),
    ).fetchall()
    files = db.execute("SELECT id, original_filename, created_at FROM attachments WHERE complaint_id = ? ORDER BY id DESC", (complaint_id,)).fetchall()
    feedback = db.execute("SELECT rating, comment FROM feedback WHERE complaint_id = ?", (complaint_id,)).fetchone()
    return render_template("citizen/complaint_detail.html", complaint=complaint, history=history, attachments=files, feedback=feedback)


@citizen.route("/complaints/<int:complaint_id>/feedback", methods=("GET", "POST"))
@login_required
def submit_feedback(complaint_id):
    if g.user["role"] != "citizen":
        return "Citizen access required.", 403
    db = get_db()
    complaint = db.execute("SELECT id, title, status FROM complaints WHERE id = ? AND citizen_id = ?", (complaint_id, g.user["id"])).fetchone()
    if complaint is None:
        from flask import abort
        abort(404)
    if complaint["status"] != "resolved":
        flash("Feedback is available after a complaint is resolved.", "error")
        return redirect(url_for("citizen.complaint_detail", complaint_id=complaint_id))
    existing = db.execute("SELECT rating, comment FROM feedback WHERE complaint_id = ?", (complaint_id,)).fetchone()
    if request.method == "GET":
        return render_template("citizen/feedback.html", complaint=complaint, feedback=existing)
    rating_value = request.form.get("rating", "").strip()
    comment = request.form.get("comment", "").strip()
    if existing:
        flash("Feedback has already been submitted for this complaint.", "error")
    elif rating_value not in {"1", "2", "3", "4", "5"}:
        flash("Choose a rating from 1 to 5.", "error")
    elif len(comment) > 1000:
        flash("Feedback must be 1000 characters or fewer.", "error")
    else:
        db.execute("INSERT INTO feedback (complaint_id, citizen_id, rating, comment) VALUES (?, ?, ?, ?)",
                   (complaint_id, g.user["id"], int(rating_value), comment))
        db.commit()
        flash("Thank you for your feedback.", "success")
    return redirect(url_for("citizen.complaint_detail", complaint_id=complaint_id))


@citizen.post("/complaints/<int:complaint_id>/reopen")
@login_required
def reopen_complaint(complaint_id):
    if g.user["role"] != "citizen":
        return "Citizen access required.", 403

    db = get_db()
    complaint = db.execute(
        "SELECT id, status FROM complaints WHERE id = ? AND citizen_id = ?",
        (complaint_id, g.user["id"]),
    ).fetchone()
    if complaint is None:
        from flask import abort
        abort(404)

    if complaint["status"] != "resolved":
        flash("Only resolved complaints can be reopened.", "error")
        return redirect(url_for("citizen.complaint_detail", complaint_id=complaint_id))

    reason = request.form.get("reason", "").strip()
    if len(reason) < 20 or len(reason) > 500:
        flash("Explain why the issue remains unresolved using 20 to 500 characters.", "error")
        return redirect(url_for("citizen.complaint_detail", complaint_id=complaint_id))

    feedback = db.execute("SELECT id FROM feedback WHERE complaint_id = ?", (complaint_id,)).fetchone()
    if feedback is not None:
        flash("A complaint with submitted resolution feedback cannot be reopened.", "error")
        return redirect(url_for("citizen.complaint_detail", complaint_id=complaint_id))

    updated = db.execute(
        """UPDATE complaints
           SET status = 'under_review', updated_at = CURRENT_TIMESTAMP
           WHERE id = ? AND citizen_id = ? AND status = 'resolved'
             AND julianday('now') - julianday(updated_at) BETWEEN 0 AND 7""",
        (complaint_id, g.user["id"]),
    )
    if updated.rowcount != 1:
        flash("Complaints can only be reopened within 7 days of resolution.", "error")
        return redirect(url_for("citizen.complaint_detail", complaint_id=complaint_id))

    db.execute(
        """INSERT INTO complaint_history
           (complaint_id, actor_id, old_status, new_status, note)
           VALUES (?, ?, 'resolved', 'under_review', ?)""",
        (complaint_id, g.user["id"], "Citizen requested reopening: " + reason),
    )
    reviewers = db.execute("SELECT id FROM users WHERE role IN ('supervisor', 'admin')").fetchall()
    for reviewer in reviewers:
        db.execute(
            "INSERT INTO notifications (user_id, complaint_id, message) VALUES (?, ?, ?)",
            (reviewer["id"], complaint_id, "A citizen has reopened a resolved complaint for review. Reason: " + reason),
        )
    db.commit()
    flash("Your complaint has been reopened and sent for review.", "success")
    return redirect(url_for("citizen.complaint_detail", complaint_id=complaint_id))
