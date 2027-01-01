from unittest import mock

import pytest

from flask_app.errors import ValidationError
from flask_app.extensions import db
from flask_app.models import User
from flask_app.services.accounts import (
    add_ldap_user,
    authenticate_ldap,
    ldap_login_blocked,
    sync_ldap_users,
)

ATTRS = {
    "sAMAccountName": [b"alice"],
    "displayName": [b"Alice Zhang"],
    "mail": [b"alice@example.com"],
    "extensionAttribute1": ["张三".encode()],
    "physicalDeliveryOfficeName": ["研发部".encode()],
}


def test_local_collision_blocks_ldap_login_and_skips_ldap_call(db_session, migrated_app, monkeypatch):
    db_session.add(User(username="admin", password="x"))
    db_session.commit()
    assert ldap_login_blocked("admin") is True
    assert ldap_login_blocked("nobody") is False
    assert ldap_login_blocked(None) is False

    monkeypatch.setitem(migrated_app.config, "LDAP_ENABLED", True)
    with mock.patch("flask_app.services.accounts._ldap_authenticate") as ldap_auth:
        assert authenticate_ldap("admin", "pw") is None
        ldap_auth.assert_not_called()


def test_authenticate_ldap_creates_ldap_user_when_enabled(db_session, migrated_app, monkeypatch):
    monkeypatch.setitem(migrated_app.config, "LDAP_ENABLED", True)
    with mock.patch(
        "flask_app.services.accounts._ldap_authenticate",
        return_value=dict(ATTRS),
    ) as ldap_auth:
        user = authenticate_ldap("alice", "pw")
    assert user is not None
    assert user.username == "alice"
    assert user.is_ldap is True
    assert user.has_usable_password() is False
    assert (user.display_name, user.email, user.name, user.department) == (
        "Alice Zhang",
        "alice@example.com",
        "张三",
        "研发部",
    )
    ldap_auth.assert_called_once()


def test_authenticate_ldap_disabled_returns_none(db_session, migrated_app, monkeypatch):
    monkeypatch.setitem(migrated_app.config, "LDAP_ENABLED", False)
    assert authenticate_ldap("alice", "pw") is None


def _entries():
    return [
        ("cn=Alice,dc=x", dict(ATTRS)),
        (
            "cn=admin,dc=x",
            {
                "sAMAccountName": [b"admin"],
                "displayName": [b"Admin LDAP"],
                "mail": [b"admin@example.com"],
            },
        ),
    ]


def test_sync_creates_updates_and_reports_conflicts(db_session):
    db_session.add(User(username="admin", password="x"))
    db_session.commit()
    first = sync_ldap_users(searcher=_entries)
    assert first == {"created": ["alice"], "updated": [], "conflicts": ["admin"]}
    alice = User.query.filter_by(username="alice").one()
    assert alice.is_ldap is True
    assert alice.has_usable_password() is False
    assert (alice.display_name, alice.email, alice.name, alice.department) == (
        "Alice Zhang",
        "alice@example.com",
        "张三",
        "研发部",
    )

    entries = _entries()
    entries[0][1]["displayName"] = [b"Alice Z"]
    entries[0][1]["extensionAttribute1"] = ["张三丰".encode()]
    entries[0][1]["physicalDeliveryOfficeName"] = ["平台部".encode()]
    second = sync_ldap_users(searcher=lambda: entries)
    assert second == {"created": [], "updated": ["alice"], "conflicts": ["admin"]}
    db_session.refresh(alice)
    assert (alice.display_name, alice.name, alice.department) == ("Alice Z", "张三丰", "平台部")


def test_sync_keeps_existing_fields_when_ldap_attributes_absent(db_session):
    user = User(
        username="bob",
        password="!",
        display_name="Bob Li",
        email="bob@example.com",
        name="李波",
        department="财务部",
        is_ldap=True,
    )
    db_session.add(user)
    db_session.commit()
    result = sync_ldap_users(
        searcher=lambda: [("cn=bob,dc=x", {"sAMAccountName": [b"bob"]})]
    )
    assert result == {"created": [], "updated": ["bob"], "conflicts": []}
    db_session.refresh(user)
    assert (user.display_name, user.email, user.name, user.department) == (
        "Bob Li",
        "bob@example.com",
        "李波",
        "财务部",
    )


def test_add_ldap_user_fetches_all_fields(db_session, migrated_app, monkeypatch):
    monkeypatch.setitem(migrated_app.config, "LDAP_ENABLED", True)
    user, created = add_ldap_user("alice", searcher=lambda username: dict(ATTRS))
    assert created is True
    assert user.username == "alice"
    assert user.is_ldap is True
    assert user.has_usable_password() is False
    assert (user.display_name, user.email, user.name, user.department) == (
        "Alice Zhang",
        "alice@example.com",
        "张三",
        "研发部",
    )


def test_add_ldap_user_updates_existing_and_keeps_missing_attrs(db_session, migrated_app, monkeypatch):
    monkeypatch.setitem(migrated_app.config, "LDAP_ENABLED", True)
    user = User(
        username="alice",
        password="!",
        display_name="Old",
        email="old@example.com",
        name="旧名",
        department="旧部门",
        is_ldap=True,
    )
    db_session.add(user)
    db_session.commit()
    updated, created = add_ldap_user(
        "alice",
        searcher=lambda username: {
            "sAMAccountName": [b"alice"],
            "displayName": [b"Alice Z"],
            "extensionAttribute1": ["张三".encode()],
            "physicalDeliveryOfficeName": ["研发部".encode()],
        },
    )
    assert created is False
    assert updated is user
    db_session.refresh(user)
    assert (user.display_name, user.email, user.name, user.department) == (
        "Alice Z",
        "old@example.com",
        "张三",
        "研发部",
    )


def test_add_ldap_user_rejects_collision_missing_blank_errors_and_disabled(
    db_session, migrated_app, monkeypatch
):
    db_session.add(User(username="admin", password="x"))
    db_session.commit()
    monkeypatch.setitem(migrated_app.config, "LDAP_ENABLED", True)
    with pytest.raises(ValidationError, match="同名本地账号已存在"):
        add_ldap_user("admin", searcher=lambda username: {"sAMAccountName": [b"admin"]})
    with pytest.raises(ValidationError, match="LDAP 中未找到用户"):
        add_ldap_user("nobody", searcher=lambda username: None)
    with pytest.raises(ValidationError, match="请输入 LDAP 用户名"):
        add_ldap_user("   ", searcher=lambda username: dict(ATTRS))

    def boom(username):
        raise RuntimeError("connection refused")

    with pytest.raises(ValidationError, match="查询 LDAP 失败"):
        add_ldap_user("alice", searcher=boom)

    monkeypatch.setitem(migrated_app.config, "LDAP_ENABLED", False)
    with pytest.raises(ValidationError, match="LDAP 未启用"):
        add_ldap_user("alice", searcher=lambda username: dict(ATTRS))


def test_ldap_required_group_is_enforced(db_session, migrated_app, monkeypatch):
    import sys
    import types

    from flask_app.services.accounts import _ldap_authenticate

    class FakeConnection:
        def __init__(self, state):
            self.state = state

        def set_option(self, *args):
            pass

        def simple_bind_s(self, dn, password=None):
            if dn == self.state["service_dn"] and password == "svc":
                return
            if dn == self.state["user_dn"] and password == "pw":
                return
            raise RuntimeError("invalid credentials")

        def search_s(self, base, scope, filter_str, attrs=None):
            if base == self.state["base"]:
                return [(self.state["user_dn"], dict(self.state["attrs"]))]
            if base == self.state["group_dn"]:
                self.state["group_filters"].append(filter_str)
                if self.state["member"]:
                    return [(self.state["group_dn"], {"cn": [b"grp"]})]
                return []
            return []

        def unbind_s(self):
            pass

    state = {
        "base": "ou=people,dc=x",
        "service_dn": "cn=svc,dc=x",
        "user_dn": "cn=alice,ou=people,dc=x",
        "group_dn": "cn=specialmgmt,dc=x",
        "attrs": dict(ATTRS),
        "member": False,
        "group_filters": [],
    }
    fake_ldap = types.ModuleType("ldap")
    fake_ldap.SCOPE_SUBTREE = 2
    fake_ldap.SCOPE_BASE = 0
    fake_ldap.OPT_REFERRALS = 8
    fake_ldap.initialize = lambda uri: FakeConnection(state)
    fake_filter = types.ModuleType("ldap.filter")
    fake_filter.escape_filter_chars = lambda value: value.replace("(", "\\28").replace(")", "\\29")
    fake_ldap.filter = fake_filter
    monkeypatch.setitem(sys.modules, "ldap", fake_ldap)
    monkeypatch.setitem(sys.modules, "ldap.filter", fake_filter)

    monkeypatch.setitem(migrated_app.config, "LDAP_ENABLED", True)
    monkeypatch.setitem(migrated_app.config, "LDAP_SERVER_URI", "ldap://fake")
    monkeypatch.setitem(migrated_app.config, "LDAP_BIND_DN", "cn=svc,dc=x")
    monkeypatch.setitem(migrated_app.config, "LDAP_BIND_PASSWORD", "svc")
    monkeypatch.setitem(migrated_app.config, "LDAP_USER_SEARCH_BASE", state["base"])
    monkeypatch.setitem(migrated_app.config, "LDAP_REQUIRED_GROUP", state["group_dn"])

    assert _ldap_authenticate("alice", "pw") is None
    assert authenticate_ldap("alice", "pw") is None
    assert state["group_filters"], "group membership query should be issued"
    assert any(state["user_dn"] in f for f in state["group_filters"])

    state["member"] = True
    user = authenticate_ldap("alice", "pw")
    assert user is not None and user.username == "alice" and user.is_ldap

    monkeypatch.setitem(migrated_app.config, "LDAP_REQUIRED_GROUP", "")
    state["member"] = False
    assert _ldap_authenticate("alice", "pw") is not None
