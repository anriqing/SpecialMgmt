from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from accounts.models import User
from initiatives.models import ActivityLog, Initiative, Membership, Role
from initiatives.services.initiatives import create_initiative, set_archived, update_initiative, update_owners

class InitiativeServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.owner2 = User.objects.create_user(username="owner2", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.init = create_initiative(actor=self.admin, name="降本专项", owner_ids=[self.owner.pk])
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)

    def test_admin_create_sets_owners_and_logs(self):
        self.assertEqual(self.init.created_by, self.admin)
        self.assertEqual(list(Membership.objects.filter(initiative=self.init, role=Role.OWNER)
                              .values_list("user_id", flat=True)), [self.owner.pk])
        self.assertTrue(ActivityLog.objects.filter(initiative=self.init, action="created").exists())

    def test_create_requires_admin_and_at_least_one_owner(self):
        with self.assertRaises(PermissionDenied):
            create_initiative(actor=self.owner, name="x", owner_ids=[self.owner.pk])
        with self.assertRaises(ValidationError):
            create_initiative(actor=self.admin, name="x", owner_ids=[])

    def test_owner_updates_info_and_changes_are_logged(self):
        update_initiative(initiative=self.init, actor=self.owner, name="降本增效", background="新背景",
                          start_date=None, end_date=None)
        self.init.refresh_from_db()
        self.assertEqual(self.init.name, "降本增效")
        log = ActivityLog.objects.filter(initiative=self.init, action="updated").latest("id")
        self.assertIn("名称", [c["field"] for c in log.changes])

    def test_member_and_archived_cannot_update(self):
        with self.assertRaises(PermissionDenied):
            update_initiative(initiative=self.init, actor=self.member, name="x", background="", start_date=None, end_date=None)
        set_archived(initiative=self.init, actor=self.admin, archived=True)
        with self.assertRaises(PermissionDenied):
            update_initiative(initiative=self.init, actor=self.owner, name="y", background="",
                              start_date=None, end_date=None)

    def test_update_owners_promotes_demotes_and_logs(self):
        update_owners(initiative=self.init, actor=self.admin, owner_ids=[self.owner.pk, self.member.pk])
        self.assertEqual(Membership.objects.get(initiative=self.init, user=self.member).role, Role.OWNER)
        update_owners(initiative=self.init, actor=self.admin, owner_ids=[self.owner.pk, self.owner2.pk])
        self.assertEqual(Membership.objects.get(initiative=self.init, user=self.member).role, Role.MEMBER)
        self.assertTrue(Membership.objects.filter(initiative=self.init, user=self.owner2, role=Role.OWNER).exists())
        self.assertTrue(ActivityLog.objects.filter(initiative=self.init, action="owner_changed").exists())
        with self.assertRaises(PermissionDenied):
            update_owners(initiative=self.init, actor=self.owner, owner_ids=[self.owner.pk])
        with self.assertRaises(ValidationError):
            update_owners(initiative=self.init, actor=self.admin, owner_ids=[])

    def test_archive_only_by_admin_and_unarchive_restores(self):
        with self.assertRaises(PermissionDenied):
            set_archived(initiative=self.init, actor=self.owner, archived=True)
        set_archived(initiative=self.init, actor=self.admin, archived=True)
        self.init.refresh_from_db()
        self.assertTrue(self.init.is_archived)
        self.assertTrue(ActivityLog.objects.filter(initiative=self.init, action="archived").exists())
        with self.assertRaises(PermissionDenied):
            update_owners(initiative=self.init, actor=self.admin, owner_ids=[self.owner2.pk])
        set_archived(initiative=self.init, actor=self.admin, archived=False)
        self.init.refresh_from_db()
        self.assertFalse(self.init.is_archived)
        self.assertTrue(ActivityLog.objects.filter(initiative=self.init, action="unarchived").exists())
