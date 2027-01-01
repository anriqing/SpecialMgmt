from unittest import mock

from flask_app.models import User
from flask_app.services.accounts import create_user

LDAP_ATTRS = {
    "sAMAccountName": [b"alice"],
    "displayName": [b"Alice Zhang"],
    "mail": [b"alice@example.com"],
    "extensionAttribute1": ["张三".encode()],
    "physicalDeliveryOfficeName": ["研发部".encode()],
}


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def test_login_required_and_staff_only(db_session, client):
    admin = create_user("admin", password="x", is_staff=True)
    member = create_user("member", password="x", display_name="普通成员")

    resp = client.get("/manage/users/")
    assert resp.status_code == 302
    assert "/login/" in resp.headers["Location"]

    _login(client, "member")
    assert client.get("/manage/users/").status_code == 403
    assert client.get("/manage/users/add-ldap/").status_code == 405
    assert client.post("/manage/users/add-ldap/", data={"username": "alice"}).status_code == 403
    assert client.post("/manage/users/sync-ldap/").status_code == 403
    client.post("/logout/")

    _login(client, "admin")
    assert client.get("/manage/users/").status_code == 200


def test_admin_sees_users_with_fields(db_session, client):
    create_user("admin", password="x", is_staff=True)
    create_user(
        "zhangsan",
        display_name="Zhang San",
        email="zs@example.com",
        name="张三",
        department="研发部",
        is_ldap=True,
    )
    _login(client, "admin")
    resp = client.get("/manage/users/")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    for text in ("用户管理", "姓名", "部门", "DisplayName", "电子邮件", "zhangsan", "张三", "研发部", "Zhang San"):
        assert text in html


def test_user_list_auto_filters(db_session, client):
    create_user("admin", password="x", is_staff=True)
    create_user("member", password="x", display_name="普通成员")
    create_user(
        "zhangsan",
        display_name="Zhang San",
        email="zs@example.com",
        name="张三",
        department="研发部",
        is_ldap=True,
        is_active=False,
    )
    _login(client, "admin")

    resp = client.get("/manage/users/?type=ldap")
    html = resp.get_data(as_text=True)
    assert "zhangsan" in html and "普通成员" not in html

    resp = client.get("/manage/users/?status=inactive")
    html = resp.get_data(as_text=True)
    assert "zhangsan" in html and "普通成员" not in html

    resp = client.get("/manage/users/?role=admin")
    html = resp.get_data(as_text=True)
    assert "admin" in html and "zhangsan" not in html

    resp = client.get("/manage/users/?q=研发")
    html = resp.get_data(as_text=True)
    assert "zhangsan" in html and "普通成员" not in html
    assert "data-auto-filter" in html
    assert "更改条件后自动筛选" in html


def test_ldap_controls_hidden_when_disabled(db_session, client, app):
    create_user("admin", password="x", is_staff=True)
    _login(client, "admin")
    resp = client.get("/manage/users/")
    html = resp.get_data(as_text=True)
    assert "LDAP_ENABLED=false" in html
    assert "/manage/users/add-ldap/" not in html


def test_add_ldap_user_actions(db_session, client, app, monkeypatch):
    monkeypatch.setitem(app.config, "LDAP_ENABLED", True)
    create_user("admin", password="x", is_staff=True)
    _login(client, "admin")
    with mock.patch(
        "flask_app.services.accounts._ldap_search_user", return_value=dict(LDAP_ATTRS)
    ) as lookup:
        resp = client.post(
            "/manage/users/add-ldap/", data={"username": "alice"}, follow_redirects=True
        )
    assert resp.status_code == 200
    lookup.assert_called_once_with("alice")
    assert "/manage/users/" in resp.request.path
    user = User.query.filter_by(username="alice").one()
    assert user.is_ldap is True
    assert (user.display_name, user.email, user.name, user.department) == (
        "Alice Zhang",
        "alice@example.com",
        "张三",
        "研发部",
    )
    html = resp.get_data(as_text=True)
    assert "已添加 LDAP 用户" in html
    assert "张三" in html
    assert "研发部" in html

    client.post("/logout/")
    client.post("/login/", data={"username": "admin", "password": "x"})
    with mock.patch("flask_app.services.accounts._ldap_search_user", return_value=dict(LDAP_ATTRS)):
        resp = client.post(
            "/manage/users/add-ldap/", data={"username": "alice"}, follow_redirects=True
        )
    assert "已更新 LDAP 用户" in resp.get_data(as_text=True)


def test_add_ldap_errors_are_flashed(db_session, client, app, monkeypatch):
    monkeypatch.setitem(app.config, "LDAP_ENABLED", True)
    create_user("admin", password="x", is_staff=True)
    _login(client, "admin")
    with mock.patch("flask_app.services.accounts._ldap_search_user", return_value=None):
        resp = client.post(
            "/manage/users/add-ldap/", data={"username": "nobody"}, follow_redirects=True
        )
    assert "LDAP 中未找到用户" in resp.get_data(as_text=True)

    with mock.patch(
        "flask_app.services.accounts._ldap_search_user",
        return_value={"sAMAccountName": [b"admin"]},
    ):
        resp = client.post(
            "/manage/users/add-ldap/", data={"username": "admin"}, follow_redirects=True
        )
    assert "同名本地账号已存在" in resp.get_data(as_text=True)

    monkeypatch.setitem(app.config, "LDAP_ENABLED", False)
    resp = client.post(
        "/manage/users/add-ldap/", data={"username": "alice"}, follow_redirects=True
    )
    assert "LDAP 未启用" in resp.get_data(as_text=True)


def test_sync_ldap_users_action_and_errors(db_session, client, app, monkeypatch):
    monkeypatch.setitem(app.config, "LDAP_ENABLED", True)
    create_user("admin", password="x", is_staff=True)
    _login(client, "admin")
    result = {"created": ["alice"], "updated": [], "conflicts": ["admin"]}
    with mock.patch("flask_app.views.users.sync_ldap_users", return_value=result):
        resp = client.post("/manage/users/sync-ldap/", follow_redirects=True)
    html = resp.get_data(as_text=True)
    assert "新增 1 人" in html
    assert "冲突跳过 1 人" in html
    assert "admin" in html

    with mock.patch("flask_app.views.users.sync_ldap_users", side_effect=RuntimeError("down")):
        resp = client.post("/manage/users/sync-ldap/", follow_redirects=True)
    assert "同步 LDAP 用户失败" in resp.get_data(as_text=True)

    client.post("/logout/")
    client.post("/login/", data={"username": "admin", "password": "x"})
    monkeypatch.setitem(app.config, "LDAP_ENABLED", False)
    resp = client.post("/manage/users/sync-ldap/", follow_redirects=True)
    assert "LDAP 未启用" in resp.get_data(as_text=True)
