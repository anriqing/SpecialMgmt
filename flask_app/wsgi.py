"""WSGI entrypoint for gunicorn / production deployment."""

from flask_app import create_app

app = create_app()
