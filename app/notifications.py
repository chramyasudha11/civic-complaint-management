from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from app.auth import login_required
from app.database import get_db

notifications = Blueprint("notifications", __name__, url_prefix="/notifications")


@notifications.get("/")
@login_required
def inbox():
    db = get_db()
    search_term = request.args.get("q", "").strip()[:100]
    selected_state = request.args.get("state", "").strip()
    if selected_state not in {"unread", "read"}:
        selected_state = ""
    filters = ["n.user_id = ?"]
    values = [g.user["id"]]
    if selected_state == "unread":
        filters.append("n.is_read = 0")
    elif selected_state == "read":
        filters.append("n.is_read = 1")
    if search_term:
        filters.append("(n.message LIKE ? OR c.title LIKE ? OR CAST(n.complaint_id AS TEXT) = ?)")
        values.extend([f"%{search_term}%", f"%{search_term}%", search_term.lstrip("#")])
    where_clause = " WHERE " + " AND ".join(filters)
    total = db.execute(
        "SELECT COUNT(*) FROM notifications n LEFT JOIN complaints c ON c.id = n.complaint_id" + where_clause,
        values,
    ).fetchone()[0]
    per_page = 10
    page_count = max((total + per_page - 1) // per_page, 1)
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    page = min(page, page_count)
    items = db.execute(
        """SELECT n.id, n.message, n.is_read, n.created_at, n.complaint_id, c.title AS complaint_title
           FROM notifications n LEFT JOIN complaints c ON c.id = n.complaint_id"""
        + where_clause + " ORDER BY n.created_at DESC, n.id DESC LIMIT ? OFFSET ?",
        values + [per_page, (page - 1) * per_page],
    ).fetchall()
    unread_count = db.execute(
        "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
        (g.user["id"],),
    ).fetchone()[0]
    return render_template(
        "notifications/inbox.html", items=items, unread_count=unread_count,
        selected_state=selected_state, search_term=search_term,
        page=page, page_count=page_count, total=total,
    )


def _inbox_context():
    selected_state = request.args.get("state", "").strip()
    if selected_state not in {"unread", "read"}:
        selected_state = ""
    return {
        "page": max(request.args.get("page", 1, type=int) or 1, 1),
        "q": request.args.get("q", "").strip()[:100],
        "state": selected_state,
    }


@notifications.post("/<int:notification_id>/read")
@login_required
def mark_read(notification_id):
    db = get_db()
    cursor = db.execute(
        "UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?",
        (notification_id, g.user["id"]),
    )
    db.commit()
    if cursor.rowcount:
        flash("Notification marked as read.", "success")
    else:
        flash("Notification not found.", "error")
    return redirect(url_for("notifications.inbox", **_inbox_context()))


@notifications.post("/read-all")
@login_required
def mark_all_read():
    db = get_db()
    cursor = db.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0", (g.user["id"],))
    db.commit()
    flash(str(cursor.rowcount) + " notification(s) marked as read.", "success")
    return redirect(url_for("notifications.inbox", **_inbox_context()))
