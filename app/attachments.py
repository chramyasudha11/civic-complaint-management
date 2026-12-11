from pathlib import Path
from uuid import uuid4

from flask import Blueprint, abort, current_app, g, redirect, request, send_from_directory, url_for, flash
from werkzeug.utils import secure_filename

from app.auth import login_required, roles_required
from app.database import get_db

attachments = Blueprint("attachments", __name__)
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "pdf"}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@attachments.post("/citizen/complaints/<int:complaint_id>/attachments")
@login_required
def upload_attachment(complaint_id):
    if g.user["role"] != "citizen":
        return "Citizen access required.", 403
    db = get_db()
    complaint = db.execute("SELECT id FROM complaints WHERE id = ? AND citizen_id = ?", (complaint_id, g.user["id"])).fetchone()
    if complaint is None:
        abort(404)
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        flash("Choose a file to upload.", "error")
        return redirect(url_for("citizen.complaint_detail", complaint_id=complaint_id))
    safe_name = secure_filename(uploaded.filename)
    if not safe_name or not allowed_file(safe_name):
        flash("Only JPG, PNG, and PDF files are accepted.", "error")
        return redirect(url_for("citizen.complaint_detail", complaint_id=complaint_id))
    stored_name = uuid4().hex + "." + safe_name.rsplit(".", 1)[1].lower()
    upload_folder = Path(current_app.config["UPLOAD_FOLDER"])
    upload_folder.mkdir(parents=True, exist_ok=True)
    uploaded.save(upload_folder / stored_name)
    db.execute(
        "INSERT INTO attachments (complaint_id, uploader_id, original_filename, stored_filename, mime_type) VALUES (?, ?, ?, ?, ?)",
        (complaint_id, g.user["id"], safe_name, stored_name, uploaded.mimetype),
    )
    db.commit()
    flash("Attachment uploaded.", "success")
    return redirect(url_for("citizen.complaint_detail", complaint_id=complaint_id))


@attachments.get("/attachments/<int:attachment_id>")
@login_required
def download_attachment(attachment_id):
    db = get_db()
    item = db.execute(
        """SELECT a.*, c.citizen_id, c.assigned_to FROM attachments a
           JOIN complaints c ON c.id = a.complaint_id WHERE a.id = ?""",
        (attachment_id,),
    ).fetchone()
    if item is None:
        abort(404)
    permitted = g.user["role"] in {"admin", "supervisor"} or item["citizen_id"] == g.user["id"] or item["assigned_to"] == g.user["id"]
    if not permitted:
        abort(404)
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], item["stored_filename"],
                               as_attachment=True, download_name=item["original_filename"])
