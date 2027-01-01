"""Staff config.ini editor."""

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from flask_app import config_store
from flask_app.forms.config_forms import ConfigForm, form_sections

config_bp = Blueprint("config", __name__)


@config_bp.route("/manage/config/", methods=["GET", "POST"])
@login_required
def config_edit():
    if not current_user.is_staff:
        abort(403)
    existing = config_store.read_values()
    if request.method == "POST":
        form = ConfigForm(request.form, existing=existing)
        if form.is_valid():
            config_store.write_values(form.resolved_values())
            flash("配置已保存到 config.ini，重启服务后生效。", "success")
            return redirect(url_for("config.config_edit"))
    else:
        form = ConfigForm(existing=existing)
    return render_template(
        "manage/config_form.html",
        form=form,
        sections=form_sections(form),
    )
