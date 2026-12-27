from datetime import date
from django.core.exceptions import ValidationError
from django.http import QueryDict
from django.test import TestCase
from initiatives.forms import parse_leftover_rows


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
            {"id": None, "title": "补充方案", "description": "d", "assignee_id": 3, "due_date": date(2027, 1, 10)}])

    def test_existing_row_keeps_id_and_blank_title_raises(self):
        ok = self._q(leftover_id=["5"], leftover_title=["改标题"], leftover_description=[""], leftover_assignee=[""], leftover_due_date=[""])
        self.assertEqual(parse_leftover_rows(ok), [
            {"id": 5, "title": "改标题", "description": "", "assignee_id": None, "due_date": None}])
        bad = self._q(leftover_id=["5"], leftover_title=[""], leftover_description=[""], leftover_assignee=[""], leftover_due_date=[""])
        with self.assertRaises(ValidationError):
            parse_leftover_rows(bad)

    def test_bad_date_raises(self):
        data = self._q(leftover_id=[""], leftover_title=["x"], leftover_description=[""], leftover_assignee=[""], leftover_due_date=["not-a-date"])
        with self.assertRaises(ValidationError):
            parse_leftover_rows(data)
