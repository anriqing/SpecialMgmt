"""Management overview page."""

from flask import Blueprint, render_template
from flask_login import login_required

from flask_app.services.insights import management_overview

insights_bp = Blueprint("insights", __name__)


@insights_bp.route("/overview/")
@login_required
def overview():
    return render_template("initiatives/overview.html", **management_overview())
