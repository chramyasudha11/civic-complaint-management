from flask import Blueprint, g, render_template
from app.auth import login_required

citizen = Blueprint("citizen", __name__, url_prefix="/citizen")


@citizen.get("/")
@login_required
def dashboard():
    if g.user["role"] != "citizen":
        return "This dashboard is for citizens only.", 403
    return render_template("citizen/dashboard.html", user=g.user)
