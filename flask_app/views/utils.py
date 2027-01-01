"""Small helpers shared by Flask views."""

from flask import abort, request

from flask_app.extensions import db


def get_or_404(model, pk):
    obj = db.session.get(model, pk)
    if obj is None:
        abort(404)
    return obj


def require_post():
    if request.method != "POST":
        abort(405)


def first_form_error(form) -> str:
    for field_name in form._fields:
        field = form._fields[field_name]
        if field.errors:
            return field.errors[0]
    if getattr(form, "non_field_errors", None):
        return form.non_field_errors[0]
    return "提交内容无效"
