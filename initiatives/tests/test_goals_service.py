from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from accounts.models import User
from initiatives.models import ActivityLog, Goal, Initiative, Membership, Role
from initiatives.services.goals import create_goal, update_goal


class GoalServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)

    def test_create_and_update_goal_with_logs(self):
        g = create_goal(initiative=self.init, actor=self.owner, title="目标一", description="说明")
        self.assertTrue(ActivityLog.objects.filter(entity_type="goal", entity_id=g.pk, action="goal_created").exists())
        update_goal(goal=g, actor=self.owner, title="目标一改", description="说明")
        g.refresh_from_db()
        log = ActivityLog.objects.filter(entity_type="goal", entity_id=g.pk).latest("id")
        self.assertEqual((log.action, log.changes), ("goal_updated", [{"field": "名称", "old": "目标一", "new": "目标一改"}]))

    def test_member_denied_and_blank_title_rejected(self):
        with self.assertRaises(PermissionDenied):
            create_goal(initiative=self.init, actor=self.member, title="x")
        with self.assertRaises(ValidationError):
            create_goal(initiative=self.init, actor=self.owner, title="  ")
        g = create_goal(initiative=self.init, actor=self.owner, title="g")
        with self.assertRaises(PermissionDenied):
            update_goal(goal=g, actor=self.member, title="y", description="")
