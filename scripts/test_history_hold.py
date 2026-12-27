"""Regression for history hold validation; runs offline, no state changes."""
import copy
import unittest
from history_hold import possible_asset_ids


class TestHistoryHold(unittest.TestCase):
    def setUp(self):
        self.rows = [{'id': 'held', 'file': 'held.jpg'},
                     {'id': 'linked', 'file': 'linked.jpg'}]
        self.schedule = {'posts': [{'images': ['linked.jpg']}],
                         'unlinked_schedule_report': {
                             'posts': [{'title': 'unlinked'}],
                             'possible_asset_ids': ['held']}}

    def test_valid(self):
        self.assertEqual(possible_asset_ids(self.schedule, self.rows), {'held'})

    def test_no_report(self):
        self.assertEqual(possible_asset_ids({'posts': []}, self.rows), set())

    def test_invalid(self):
        for field in (None, 'held', ['held', 'held'], ['unknown'], ['linked']):
            with self.subTest(field=field):
                schedule = copy.deepcopy(self.schedule)
                if field is None:
                    del schedule['unlinked_schedule_report']['possible_asset_ids']
                else:
                    schedule['unlinked_schedule_report']['possible_asset_ids'] = field
                with self.assertRaises(ValueError):
                    possible_asset_ids(schedule, self.rows)


if __name__ == '__main__':
    unittest.main()
