from django.test import TestCase
from accounts.models import User
from initiatives.models import Initiative, Membership, Role
from initiatives.services.initiatives import create_initiative, set_archived
from initiatives.services.members import add_member


class MemberViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x", display_name="负责人")
        self.member = User.objects.create_user(username="member", password="x", display_name="成员甲")
        self.newbie = User.objects.create_user(username="newbie", password="x", display_name="新人乙")
        self.init = create_initiative(actor=self.admin, name="A", owner_ids=[self.owner.pk])
        add_member(initiative=self.init, actor=self.owner, user=self.member)

    def test_owner_sees_members_adds_and_removes(self):
        self.client.force_login(self.owner)
        resp = self.client.get(f"/initiatives/{self.init.pk}/members/")
        self.assertContains(resp, "成员甲")
        resp = self.client.post(f"/initiatives/{self.init.pk}/members/add/", {"user": self.newbie.pk})
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/members/")
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.newbie, role=Role.MEMBER).exists())
        resp = self.client.post(f"/initiatives/{self.init.pk}/members/{self.newbie.pk}/remove/")
        self.assertRedirects(resp, f"/initiatives/{self.init.pk}/members/")
        self.assertFalse(Membership.objects.filter(initiative=self.init, user=self.newbie).exists())

    def test_owner_row_cannot_be_removed_and_duplicate_shows_error(self):
        self.client.force_login(self.owner)
        resp = self.client.post(f"/initiatives/{self.init.pk}/members/{self.owner.pk}/remove/", follow=True)
        self.assertContains(resp, "不能移除 Owner")
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.owner).exists())
        resp = self.client.post(f"/initiatives/{self.init.pk}/members/add/", {"user": self.member.pk}, follow=True)
        self.assertContains(resp, "已是专项成员")

    def test_member_and_outsider_cannot_change_members(self):
        for u in (self.member, self.newbie):
            self.client.force_login(u)
            self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/members/add/", {"user": self.newbie.pk}).status_code, 403)
            self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/members/{self.member.pk}/remove/").status_code, 403)

    def test_archived_blocks_changes(self):
        set_archived(initiative=self.init, actor=self.admin, archived=True)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(f"/initiatives/{self.init.pk}/members/add/", {"user": self.newbie.pk}).status_code, 403)

    def test_member_list_auto_filters_by_keyword_and_role(self):
        self.client.force_login(self.owner)
        base = f"/initiatives/{self.init.pk}/members/"

        def member_usernames(resp):
            return [membership.user.username for membership in resp.context["members"]]

        resp = self.client.get(base + "?role=owner")
        self.assertEqual(member_usernames(resp), ["owner"])

        resp = self.client.get(base + "?role=member")
        self.assertEqual(member_usernames(resp), ["member"])

        resp = self.client.get(base + "?q=成员甲")
        self.assertEqual(member_usernames(resp), ["member"])
        self.assertContains(resp, "data-auto-filter")
        self.assertContains(resp, "更改条件后自动筛选")
