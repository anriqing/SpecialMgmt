from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from accounts.models import User
from initiatives.models import ActivityLog, Initiative, Membership, Role
from initiatives.services.members import add_member, ensure_member, remove_member

class MemberServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.newbie = User.objects.create_user(username="newbie", password="x", display_name="新人")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)

    def test_owner_adds_and_removes_member_with_logs(self):
        m = add_member(initiative=self.init, actor=self.owner, user=self.newbie)
        self.assertEqual(m.role, Role.MEMBER)
        self.assertTrue(ActivityLog.objects.filter(initiative=self.init, action="member_added").exists())
        with self.assertRaises(ValidationError):
            add_member(initiative=self.init, actor=self.owner, user=self.newbie)
        remove_member(initiative=self.init, actor=self.owner, user=self.newbie)
        self.assertFalse(Membership.objects.filter(initiative=self.init, user=self.newbie).exists())
        self.assertTrue(ActivityLog.objects.filter(initiative=self.init, action="member_removed").exists())

    def test_member_cannot_manage_and_owner_cannot_be_removed(self):
        with self.assertRaises(PermissionDenied):
            add_member(initiative=self.init, actor=self.member, user=self.newbie)
        with self.assertRaises(PermissionDenied):
            remove_member(initiative=self.init, actor=self.member, user=self.newbie)
        with self.assertRaises(ValidationError):
            remove_member(initiative=self.init, actor=self.owner, user=self.owner)

    def test_ensure_member_is_idempotent_and_silent(self):
        before = ActivityLog.objects.count()
        m1 = ensure_member(initiative=self.init, user=self.owner)
        self.assertEqual(m1.role, Role.OWNER)
        m2 = ensure_member(initiative=self.init, user=self.newbie)
        m3 = ensure_member(initiative=self.init, user=self.newbie)
        self.assertEqual(m2.pk, m3.pk)
        self.assertEqual(ActivityLog.objects.count(), before)
