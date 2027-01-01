import pytest
from flask_migrate import upgrade

from flask_app import create_app
from flask_app.config import BASE_DIR
from flask_app.extensions import db


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "SQLITE_PATH": str(tmp_path / "test.sqlite3"),
            "MEDIA_ROOT": str(tmp_path / "media"),
            "SECRET_KEY": "test-secret",
            "EMAIL_ENABLED": False,
            "LDAP_ENABLED": False,
            "WTF_CSRF_ENABLED": False,
        }
    )
    yield application


@pytest.fixture
def migrated_app(app):
    with app.app_context():
        upgrade(directory=str(BASE_DIR / "migrations"))
    yield app


@pytest.fixture
def db_session(migrated_app):
    with migrated_app.app_context():
        yield db.session
        db.session.rollback()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def migrated_client(migrated_app):
    return migrated_app.test_client()


@pytest.fixture
def app_context(app):
    with app.app_context():
        yield
