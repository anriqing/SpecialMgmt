from django.test import TestCase
from accounts.models import User
from initiatives.models import Initiative, Task, TaskKind
from initiatives.services.history import human_diff, log_activity


class HistoryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.user)
        self.task = Task.objects.create(initiative=self.init, kind=TaskKind.OTHER, title="t", created_by=self.user)

    def test_log_activity_records_entity_and_payload(self):
        log = log_activity(initiative=self.init, actor=self.user, entity=self.task, action="updated",
                           summary="修改任务", changes=[{"field": "标题", "old": "a", "new": "b"}], note="备注")
        log.refresh_from_db()
        self.assertEqual((log.entity_type, log.entity_id), ("task", self.task.pk))
        self.assertEqual(log.changes, [{"field": "标题", "old": "a", "new": "b"}])
        self.assertEqual(log.note, "备注")

    def test_human_diff_only_labels_changed_keys_in_order(self):
        diff = human_diff({"title": "a", "due": None}, {"title": "b", "due": None, "extra": 1},
                          {"title": "标题", "due": "截止日期", "extra": "多余"})
        self.assertEqual(diff, [{"field": "标题", "old": "a", "new": "b"}])

    def test_human_diff_none_becomes_dash(self):
        self.assertEqual(human_diff({"x": None}, {"x": "1"}, {"x": "X"}), [{"field": "X", "old": "—", "new": "1"}])
