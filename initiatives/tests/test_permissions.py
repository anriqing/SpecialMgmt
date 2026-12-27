from django.test import TestCase
from accounts.models import User
from initiatives.models import Initiative, Membership, Role, Task, TaskKind, TaskStatus, Attachment
from initiatives.services.permissions import (
    can_delete_attachment, can_edit_initiative, can_edit_task, can_toggle_archive,
    can_update_task_progress, can_upload_attachment, get_role, is_owner, is_system_admin,
)


class PermissionTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="x", is_staff=True)
        self.owner = User.objects.create_user(username="owner", password="x")
        self.member = User.objects.create_user(username="member", password="x")
        self.outsider = User.objects.create_user(username="outsider", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.admin)
        Membership.objects.create(initiative=self.init, user=self.owner, role=Role.OWNER)
        Membership.objects.create(initiative=self.init, user=self.member, role=Role.MEMBER)
        self.task = Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title="t",
                                        assignee=self.member, created_by=self.owner)

    def test_roles_and_admin_override(self):
        self.assertEqual(get_role(self.owner, self.init), Role.OWNER)
        self.assertEqual(get_role(self.member, self.init), Role.MEMBER)
        self.assertIsNone(get_role(self.outsider, self.init))
        self.assertTrue(is_owner(self.admin, self.init))
        self.assertFalse(is_owner(self.member, self.init))
        self.assertTrue(is_system_admin(self.admin))
        self.assertFalse(is_system_admin(self.owner))

    def test_archived_blocks_editing_but_admin_can_toggle(self):
        self.init.is_archived = True
        self.init.save()
        self.assertFalse(can_edit_initiative(self.owner, self.init))
        self.assertFalse(can_edit_initiative(self.admin, self.init))
        self.assertTrue(can_toggle_archive(self.admin))
        self.assertFalse(can_toggle_archive(self.owner))

    def test_progress_update_matrix(self):
        self.assertTrue(can_update_task_progress(self.member, self.task))
        self.assertTrue(can_update_task_progress(self.owner, self.task))
        self.assertTrue(can_update_task_progress(self.admin, self.task))
        self.assertFalse(can_update_task_progress(self.outsider, self.task))
        self.task.assignee = None
        self.assertFalse(can_update_task_progress(self.member, self.task))
        self.assertTrue(can_update_task_progress(self.owner, self.task))
        self.task.assignee = self.member
        self.task.status = TaskStatus.CANCELLED
        self.assertFalse(can_update_task_progress(self.member, self.task))
        self.task.status = TaskStatus.IN_PROGRESS
        self.init.is_archived = True
        self.init.save()
        self.assertFalse(can_update_task_progress(self.member, self.task))
        self.assertFalse(can_update_task_progress(self.admin, self.task))

    def test_attachment_permissions(self):
        from django.contrib.contenttypes.models import ContentType
        ct = ContentType.objects.get_for_model(Task)
        att = Attachment.objects.create(content_type=ct, object_id=self.task.pk, file="attachments/a.txt",
                                        original_name="a.txt", size=1, uploaded_by=self.member)
        self.assertTrue(can_upload_attachment(self.member, self.task))
        self.assertTrue(can_upload_attachment(self.owner, self.task))
        self.assertFalse(can_upload_attachment(self.outsider, self.task))
        self.assertFalse(can_upload_attachment(self.member, self.init))
        self.assertTrue(can_delete_attachment(self.member, att))
        self.assertTrue(can_delete_attachment(self.owner, att))
        self.assertFalse(can_delete_attachment(self.outsider, att))
        att.uploaded_by = self.owner
        att.save()
        self.assertFalse(can_delete_attachment(self.member, att))
