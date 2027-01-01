from flask_app.extensions import db
from flask_app.models import Membership, Role
from flask_app.services.accounts import create_user
from flask_app.services.initiatives import create_initiative, set_archived
from flask_app.services.members import add_member


def _login(client, username, password="x"):
    return client.post("/login/", data={"username": username, "password": password})


def _world(db_session):
    admin = create_user("admin", password="x", is_staff=True)
    owner = create_user("owner", password="x", display_name="负责人")
    member = create_user("member", password="x", display_name="成员甲")
    newbie = create_user("newbie", password="x", display_name="新人乙")
    initiative = create_initiative(actor=admin, name="A", owner_ids=[owner.id])
    add_member(initiative=initiative, actor=owner, user=member)
    return admin, owner, member, newbie, initiative


def test_owner_sees_adds_and_removes_members(db_session, client):
    _admin, owner, member, newbie, initiative = _world(db_session)
    _login(client, "owner")
    html = client.get(f"/initiatives/{initiative.id}/members/").get_data(as_text=True)
    assert "成员甲" in html
    resp = client.post(f"/initiatives/{initiative.id}/members/add/", data={"user": newbie.id})
    assert resp.status_code == 302
    assert resp.headers["Location"] == f"/initiatives/{initiative.id}/members/"
    assert db_session.scalar(
        db.select(Membership.role).where(
            Membership.initiative_id == initiative.id, Membership.user_id == newbie.id
        )
    ) == Role.MEMBER
    resp = client.post(f"/initiatives/{initiative.id}/members/{newbie.id}/remove/")
    assert resp.status_code == 302
    assert db_session.scalar(
        db.select(Membership.id).where(
            Membership.initiative_id == initiative.id, Membership.user_id == newbie.id
        )
    ) is None


def test_owner_removal_and_duplicate_flash_errors(db_session, client):
    _admin, owner, member, _newbie, initiative = _world(db_session)
    _login(client, "owner")
    html = client.post(
        f"/initiatives/{initiative.id}/members/{owner.id}/remove/", follow_redirects=True
    ).get_data(as_text=True)
    assert "不能移除 Owner" in html
    assert db_session.scalar(
        db.select(Membership.id).where(
            Membership.initiative_id == initiative.id, Membership.user_id == owner.id
        )
    )
    html = client.post(
        f"/initiatives/{initiative.id}/members/add/", data={"user": member.id}, follow_redirects=True
    ).get_data(as_text=True)
    assert "已是专项成员" in html


def test_member_and_outsider_cannot_change_members(db_session, client):
    _admin, _owner, member, newbie, initiative = _world(db_session)
    for username in ("member", "newbie"):
        _login(client, username)
        assert client.post(
            f"/initiatives/{initiative.id}/members/add/", data={"user": newbie.id}
        ).status_code == 403
        assert client.post(
            f"/initiatives/{initiative.id}/members/{member.id}/remove/"
        ).status_code == 403
        client.post("/logout/")


def test_archived_blocks_changes_and_filters(db_session, client):
    admin, owner, member, newbie, initiative = _world(db_session)
    _login(client, "owner")
    base = f"/initiatives/{initiative.id}/members/"
    html = client.get(base + "?role=owner").get_data(as_text=True)
    assert '<td class="is-strong">负责人</td>' in html
    assert '<td class="is-strong">成员甲</td>' not in html
    html = client.get(base + "?role=member").get_data(as_text=True)
    assert '<td class="is-strong">成员甲</td>' in html
    assert '<td class="is-strong">负责人</td>' not in html
    html = client.get(base + "?q=成员甲").get_data(as_text=True)
    assert '<td class="is-strong">成员甲</td>' in html
    assert '<td class="is-strong">负责人</td>' not in html
    assert "data-auto-filter" in html
    assert "更改条件后自动筛选" in html

    set_archived(initiative=initiative, actor=admin, archived=True)
    assert client.post(base + "add/", data={"user": newbie.id}).status_code == 403
