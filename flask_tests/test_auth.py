import base64
import hashlib

from flask_app.extensions import db
from flask_app.models import User
from flask_app.services.accounts import authenticate_local, create_user, verify_password


def _django_hash(password, salt="salt", iterations=390000):
    digest = base64.b64encode(
        hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations)
    ).decode().strip()
    return f"pbkdf2_sha256${iterations}${salt}${digest}"


def test_login_page_and_local_login(db_session, client):
    user = create_user("alice", password="pw12345!", display_name="爱丽丝")
    resp = client.get("/login/")
    assert resp.status_code == 200
    assert "登录" in resp.get_data(as_text=True)
    resp = client.post("/login/", data={"username": "alice", "password": "pw12345!"})
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/"
    with client.session_transaction() as session:
        assert session["_user_id"] == str(user.id)


def test_verify_django_pbkdf2_and_werkzeug_hashes(db_session):
    legacy = User(username="legacy", password=_django_hash("pw12345!"))
    db_session.add(legacy)
    db_session.commit()
    assert verify_password(legacy, "pw12345!") is True
    assert verify_password(legacy, "wrong") is False

    fresh = create_user("fresh", password="another-pass")
    assert fresh.password != "another-pass"
    assert verify_password(fresh, "another-pass") is True


def test_ldap_user_and_inactive_user_cannot_use_local_password(db_session):
    ldap_user = create_user("bob", password="pw12345!", is_ldap=True)
    inactive = create_user("carol", password="pw12345!", is_active=False)
    active = create_user("dave", password="pw12345!")
    assert authenticate_local("bob", "pw12345!") is None
    assert authenticate_local("carol", "pw12345!") is None
    assert authenticate_local("dave", "pw12345!").id == active.id
    assert authenticate_local("dave", "wrong") is None
    ldap_created_without_password = create_user("erin", is_ldap=True)
    assert ldap_created_without_password.password.startswith("!")


def test_login_rejects_wrong_password_and_respects_next(db_session, client):
    create_user("alice", password="pw12345!")
    resp = client.post("/login/", data={"username": "alice", "password": "bad"})
    assert resp.status_code == 200
    assert "用户名或密码错误" in resp.get_data(as_text=True)

    resp = client.post(
        "/login/",
        data={"username": "alice", "password": "pw12345!", "next": "//evil.example"},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/"

    resp = client.post(
        "/login/",
        data={"username": "alice", "password": "pw12345!", "next": "/overview/"},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/overview/"


def test_logout_and_protected_redirect(db_session, client):
    create_user("alice", password="pw12345!")
    resp = client.get("/manage/users/")
    assert resp.status_code == 302
    assert "/login/" in resp.headers["Location"]
    assert "next=" in resp.headers["Location"]

    client.post("/login/", data={"username": "alice", "password": "pw12345!"})
    resp = client.post("/logout/")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/login/"
    with client.session_transaction() as session:
        assert "_user_id" not in session


def test_deactivated_user_session_is_rejected_on_next_request(db_session, client):
    user = create_user("alice", password="pw12345!")
    assert client.post("/login/", data={"username": "alice", "password": "pw12345!"}).status_code == 302
    assert client.get("/my-tasks/").status_code == 200
    user.is_active = False
    db_session.commit()
    resp = client.get("/my-tasks/")
    assert resp.status_code == 302
    assert "/login/" in resp.headers["Location"]


def test_backslash_next_is_rejected(db_session, client):
    create_user("alice", password="pw12345!")
    for candidate in ("/\\evil.example", "\\\\evil.example", "/%5Cevil.example"):
        resp = client.post(
            "/login/",
            data={"username": "alice", "password": "pw12345!", "next": candidate},
        )
        assert resp.status_code == 302
        assert "evil.example" not in resp.headers["Location"], candidate
        client.post("/logout/")
