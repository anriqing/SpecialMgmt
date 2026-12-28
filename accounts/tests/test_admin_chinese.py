from django.test import TestCase

from accounts.models import User
from initiatives.models import Initiative
from initiatives.services.history import log_activity


class AdminChineseTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin", password="x", is_staff=True, is_superuser=True
        )
        self.client.force_login(self.admin)

    def test_admin_index_uses_chinese_app_and_model_names(self):
        resp = self.client.get("/admin/")
        self.assertEqual(resp.status_code, 200)
        for text in ("后台管理", "专项管理", "账号管理", "操作记录", "会议纪要", "模型名称"):
            self.assertContains(resp, text)
        for text in ("Accounts", "Initiatives", "Activity logs", "Model name", "Add link"):
            self.assertNotContains(resp, text)

    def test_admin_change_forms_use_chinese_labels_and_permissions(self):
        resp = self.client.get(f"/admin/accounts/user/{self.admin.pk}/change/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "用户权限")
        self.assertContains(resp, "账号管理｜用户｜新增")
        self.assertContains(resp, "显示名称")
        self.assertNotContains(resp, "Can add user")

        initiative = Initiative.objects.create(name="中文后台专项", created_by=self.admin)
        resp = self.client.get(f"/admin/initiatives/initiative/{initiative.pk}/change/")
        self.assertContains(resp, "专项名称")
        self.assertContains(resp, "背景说明")
        self.assertNotContains(resp, "Initiative")

    def test_activity_log_admin_list_uses_summary_not_object_repr(self):
        initiative = Initiative.objects.create(name="日志专项", created_by=self.admin)
        log_activity(
            initiative=initiative,
            actor=self.admin,
            entity=initiative,
            action="updated",
            summary="更新专项「日志专项」",
        )
        resp = self.client.get("/admin/initiatives/activitylog/")
        self.assertContains(resp, "更新专项「日志专项」")
        self.assertNotContains(resp, "ActivityLog object")
