from datetime import date
from django.core.exceptions import ValidationError
from django.http import QueryDict
from django.test import TestCase

from accounts.models import User
from initiatives.forms import MeetingForm, SubGoalForm, parse_leftover_rows, user_label
from initiatives.models import Goal, Initiative


class ParseLeftoverRowsTests(TestCase):
    def _q(self, **lists):
        q = QueryDict(mutable=True)
        for k, v in lists.items():
            q.setlist(k, v)
        return q

    def test_blank_rows_skipped_and_values_parsed(self):
        data = self._q(leftover_id=["", ""], leftover_title=["", "补充方案"], leftover_description=["", "d"],
                       leftover_assignee=["", "3"], leftover_due_date=["", "2027-01-10"])
        self.assertEqual(parse_leftover_rows(data), [
            {"id": None, "title": "补充方案", "description": "d", "assignee_id": 3, "due_date": date(2027, 1, 10), "goal_id": None}])

    def test_goal_is_parsed(self):
        data = self._q(leftover_id=[""], leftover_title=["兼子目标"], leftover_description=[""],
                       leftover_assignee=[""], leftover_due_date=[""], leftover_goal=["7"])
        self.assertEqual(parse_leftover_rows(data), [
            {"id": None, "title": "兼子目标", "description": "", "assignee_id": None, "due_date": None, "goal_id": 7}])

    def test_existing_row_keeps_id_and_blank_title_raises(self):
        ok = self._q(leftover_id=["5"], leftover_title=["改标题"], leftover_description=[""], leftover_assignee=[""], leftover_due_date=[""])
        self.assertEqual(parse_leftover_rows(ok), [
            {"id": 5, "title": "改标题", "description": "", "assignee_id": None, "due_date": None, "goal_id": None}])
        bad = self._q(leftover_id=["5"], leftover_title=[""], leftover_description=[""], leftover_assignee=[""], leftover_due_date=[""])
        with self.assertRaises(ValidationError):
            parse_leftover_rows(bad)

    def test_bad_date_raises(self):
        data = self._q(leftover_id=[""], leftover_title=["x"], leftover_description=[""], leftover_assignee=[""], leftover_due_date=["not-a-date"])
        with self.assertRaises(ValidationError):
            parse_leftover_rows(data)


class MeetingFormTests(TestCase):
    def test_user_fields_use_name_when_synced_from_ldap(self):
        user = User.objects.create_user(
            username="zhangsan", password="x", display_name="Zhang San", name="张三"
        )
        self.assertEqual(user_label(user), "张三")
        form = MeetingForm()
        self.assertEqual(form.fields["host"].label_from_instance(user), "张三")
        self.assertEqual(form.fields["attendees"].label_from_instance(user), "张三")
        self.assertEqual(form.assignee_options(), [{"pk": user.pk, "label": "张三"}])

        initiative = Initiative.objects.create(name="A", created_by=user)
        subgoal_form = SubGoalForm(initiative=initiative)
        self.assertEqual(subgoal_form.fields["assignee"].label_from_instance(user), "张三")

    def test_meeting_textareas_are_tall(self):
        form = MeetingForm()
        self.assertGreaterEqual(form.fields["content"].widget.attrs["rows"], 10)
        self.assertGreaterEqual(form.fields["conclusions"].widget.attrs["rows"], 8)

    def test_goal_options_are_scoped_to_initiative(self):
        user = User.objects.create_user(username="owner", password="x")
        initiative = Initiative.objects.create(name="A", created_by=user)
        g1 = Goal.objects.create(initiative=initiative, title="接口优化", created_by=user)
        Goal.objects.create(initiative=initiative, title="大屏优化", created_by=user)
        other = Initiative.objects.create(name="B", created_by=user)
        Goal.objects.create(initiative=other, title="其他专项目标", created_by=user)

        form = MeetingForm(initiative=initiative)
        self.assertEqual(
            form.goal_options(),
            [
                {"pk": g1.pk, "title": "接口优化"},
                {"pk": form.goal_options()[1]["pk"], "title": "大屏优化"},
            ],
        )
        self.assertEqual(MeetingForm().goal_options(), [])
