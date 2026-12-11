from flask import Blueprint, g, render_template
from app.auth import roles_required

staff = Blueprint("staff", __name__)


@staff.get("/staff")
@roles_required("employee", "supervisor", "admin")
def dashboard():
    return render_template("staff/dashboard.html", user=g.user)


@staff.get("/admin")
@roles_required("admin")
def admin_dashboard():
    return render_template("staff/admin.html", user=g.user)
