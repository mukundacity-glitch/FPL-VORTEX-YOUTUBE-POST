from datetime import datetime,timedelta,timezone
import unittest
from day2.data import require_results_included


class Completeness(unittest.TestCase):
    now=datetime(2026,12,22,20,tzinfo=timezone.utc)

    def fixture(self,hours,finished=True):
        return {"finished":finished,"kickoff_time":(self.now-timedelta(hours=hours)).isoformat()}

    def test_days_old_forecast_is_accepted(self):
        require_results_included(self.now-timedelta(days=4),[self.fixture(120),self.fixture(-48,False)])

    def test_missing_result_is_rejected(self):
        with self.assertRaises(ValueError):
            require_results_included(self.now-timedelta(days=4),[self.fixture(24)])
