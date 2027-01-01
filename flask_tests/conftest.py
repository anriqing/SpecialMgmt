import pytest

from flask_app import create_app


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
def client(app):
    return app.test_client()


@pytest.fixture
def app_context(app):
    with app.app_context():
        yield
