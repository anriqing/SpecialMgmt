from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from accounts.models import User
from initiatives.models import Goal, Initiative, Task, TaskKind, TaskStatus
from initiatives.services.progress import goal_progress, initiative_progress, task_stats

class ProgressTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u", password="x")
        self.init = Initiative.objects.create(name="A", created_by=self.user)
        self.goal = Goal.objects.create(initiative=self.init, title="G1", created_by=self.user)

    def _task(self, **kw):
        defaults = dict(initiative=self.init, kind=TaskKind.SUBGOAL, goal=self.goal, title="t", created_by=self.user)
        defaults.update(kw)
        return Task.objects.create(**defaults)

    def test_goal_progress_rounds_half_up_and_ignores_cancelled_and_other_kinds(self):
        self._task(progress=50, status=TaskStatus.IN_PROGRESS)
        self._task(progress=51, status=TaskStatus.IN_PROGRESS)
        self._task(progress=0, status=TaskStatus.CANCELLED)
        self._task(kind=TaskKind.OTHER, progress=100, status=TaskStatus.DONE)
        self.assertEqual(goal_progress(self.goal), 51)  # 50.5 -> 51

    def test_empty_goal_returns_none(self):
        self.assertIsNone(goal_progress(self.goal))

    def test_initiative_progress_averages_goals_and_skips_empty(self):
        g2 = Goal.objects.create(initiative=self.init, title="G2", created_by=self.user)
        g3 = Goal.objects.create(initiative=self.init, title="G3", created_by=self.user)
        self._task(goal=self.goal, progress=100, status=TaskStatus.DONE)
        self._task(goal=g3, progress=0, status=TaskStatus.NOT_STARTED)
        # g2 没有子目标，被跳过 → (100 + 0) / 2 = 50
        self.assertEqual(initiative_progress(self.init), 50)
        self.assertIsNone(initiative_progress(Initiative.objects.create(name="empty", created_by=self.user)))

    @override_settings(REMINDER_DAYS_BEFORE=3)
    def test_task_stats_keys_and_counts(self):
        today = timezone.localdate()
        self._task(status=TaskStatus.NOT_STARTED)
        self._task(status=TaskStatus.IN_PROGRESS, due_date=today - timedelta(days=1))
        self._task(status=TaskStatus.IN_PROGRESS, due_date=today + timedelta(days=1))
        self._task(status=TaskStatus.DONE, progress=100, due_date=today - timedelta(days=5))
        self._task(status=TaskStatus.CANCELLED, due_date=today - timedelta(days=5))
        stats = task_stats(self.init)
        self.assertEqual(stats, {"not_started": 1, "in_progress": 2, "done": 1, "cancelled": 1,
                                 "overdue": 1, "upcoming": 1, "total": 5})
